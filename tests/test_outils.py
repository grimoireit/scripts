# Banc d'essai de controle/outils.py : regles d'un outil, archive, versions, publication.
#
# Chaque cas part d'un outil sain, pose dans un depot jetable, y change une seule chose, puis
# verifie que le controle dit exactement ce qui est attendu.
#
# Lancement : python3 -m unittest discover -s tests. Il faut git. Sous Windows, les cas qui
# demandent un lien symbolique sont sautes.

import contextlib
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from banc import RACINE, Depot, effacer, executer, trouver

import outils

SCRIPT = RACINE / 'controle' / 'outils.py'
TEXTES = RACINE / 'controle' / 'textes'
AVERTISSEMENT = [ligne for ligne in (TEXTES / 'avertissement.txt').read_text(encoding='ascii').splitlines() if ligne]
AVERTISSEMENT_DU_SITE = (TEXTES / 'avertissement.md').read_text(encoding='utf-8').strip()

LICENCE_D_ESSAI = 'MIT License\n\nTexte de licence du banc.\n'
LISEZ_MOI_DU_DEPOT = '# Depot du banc\n\n' + AVERTISSEMENT_DU_SITE + '\n'

RUBRIQUES = [
    ("Ce qu'il fait", 'il affiche une ligne.'),
    ('Ou le lancer', 'sur un poste Windows, dans PowerShell.'),
    ("Ce qu'il modifie", 'rien.'),
    ('Teste sur', 'Windows 11 24H2, Windows PowerShell 5.1.'),
    ('Version', '1.0.0'),
]

# L'empreinte de l'archive de l'outil sain. Elle ne change que si le format de l'archive change :
# c'est ce qu'il ne faut pas faire, car l'empreinte des versions deja publiees changerait avec.
EMPREINTE_DE_L_OUTIL_SAIN = '7e49ee94bf2607003aa09b7b4e4ef5c3692252cd6cf2760a7f7d4b8d6edcd8e7'


def en_tete(marque='# ', version='1.0.0', sans=(), avertissement=None, avant=()):
    """Les lignes d'en-tete d'un script : titre, rubriques, avertissement."""
    lignes = list(avant) + [marque + 'Essai - outil d essai du banc', marque.rstrip()]
    for nom, valeur in RUBRIQUES:
        if nom in sans:
            continue
        lignes.append('%s%-16s : %s' % (marque, nom, version if nom == 'Version' else valeur))
    lignes.append(marque.rstrip())
    lignes += [(marque + ligne) for ligne in (AVERTISSEMENT if avertissement is None else avertissement)]
    return lignes


def script_powershell(suite=("Write-Output 'essai'",), **options):
    return '\n'.join(en_tete(**options) + [''] + list(suite)) + '\n'


def manifeste(**changements):
    donnees = {
        'resume': "Outil d'essai du banc : il affiche une ligne et ne modifie rien.",
        'version': '1.0.0',
        'teste_sur': ['Windows 11 24H2, Windows PowerShell 5.1'],
        'teste_le': '2026-12-01',
        'journal': [{'version': '1.0.0', 'date': '2026-12-02', 'note': 'Première version.'}],
        'empreinte': '0' * 64,
    }
    for cle, valeur in changements.items():
        if valeur is None:
            donnees.pop(cle, None)
        else:
            donnees[cle] = valeur
    return json.dumps(donnees, indent=2, ensure_ascii=False) + '\n'


def outil_sain():
    return {
        'outil.json': manifeste(),
        'Essai.ps1': script_powershell(),
        'README.md': '# Essai\n\nOutil d’essai du banc : il affiche une ligne.\n',
    }


class Banc(unittest.TestCase):
    maxDiff = None

    def depot(self, fichiers=None, nom='essai', sceller=True, lisez_moi=LISEZ_MOI_DU_DEPOT):
        """Un depot jetable qui contient un outil ; fichiers remplace ou complete l'outil sain."""
        depot = Depot()
        depot.__enter__()
        self.addCleanup(depot.__exit__)
        depot.poser(
            {
                'LICENSE': LICENCE_D_ESSAI,
                'README.md': lisez_moi,
                'controle/textes/avertissement.txt': (TEXTES / 'avertissement.txt').read_bytes(),
                'controle/textes/avertissement.md': (TEXTES / 'avertissement.md').read_bytes(),
                'controle/textes/publication.md': (TEXTES / 'publication.md').read_bytes(),
            }
        )
        contenu = outil_sain()
        for chemin, valeur in (fichiers or {}).items():
            if valeur is None:
                contenu.pop(chemin, None)
            else:
                contenu[chemin] = valeur
        depot.poser({'outils/%s/%s' % (nom, chemin): valeur for chemin, valeur in contenu.items()})
        if sceller:
            self.sceller(depot, nom)
        return depot

    def commande(self, depot, *arguments):
        """Lance une commande du script dans ce processus ; renvoie (code de retour, sortie)."""
        sortie = io.StringIO()
        with contextlib.redirect_stdout(sortie), contextlib.redirect_stderr(sortie):
            code = outils.main(['--racine', str(depot.dossier)] + list(arguments))
        return code, sortie.getvalue()

    def sceller(self, depot, nom='essai'):
        """Inscrit dans le manifeste l'empreinte de l'archive, quand elle peut etre composee."""
        self.commande(depot, 'empreinte', nom, '--ecrire')

    def controler(self, depot):
        lignes = []
        rapport = outils.Rapport(lignes.append)
        liste = outils.controler(depot.dossier, rapport)
        return rapport, '\n'.join(lignes), liste

    def accepte(self, depot, contient=()):
        rapport, texte, liste = self.controler(depot)
        self.assertEqual(rapport.mauvais, 0, texte)
        for attendu in contient:
            self.assertIn(attendu, texte)
        return liste

    def refuse(self, depot, contient, absent=(), nombre=1):
        rapport, texte, _ = self.controler(depot)
        self.assertEqual(rapport.mauvais, nombre, texte)
        for attendu in [contient] if isinstance(contient, str) else contient:
            self.assertIn(attendu, texte)
        for interdit in absent:
            self.assertNotIn(interdit, texte)
        return texte

    def archive(self, depot, nom='essai'):
        """Les octets de l'archive de l'outil, tels que le controle les compose."""
        _, texte, liste = self.controler(depot)
        outil = next(un for un in liste if un.nom == nom)
        self.assertIsNotNone(outil.archive, texte)
        return outil.archive


class OutilSain(Banc):
    def test_l_outil_sain_passe(self):
        liste = self.accepte(
            self.depot(),
            [
                'OK          README.md : avertissement de responsabilite present',
                'Outil essai',
                'OK          manifeste : version 1.0.0, essai du 2026-12-01',
                'OK          2 fichier(s), dont 1 script(s)',
                'OK          en-tete de Essai.ps1 : rubriques, version et avertissement',
                'OK          aucune adresse, aucun identifiant ni aucune adresse e-mail hors des valeurs d exemple',
                'OK          archive essai-1.0.0.zip : ',
                'OK          version 1.0.0 : nouvelle, publiee des la fusion dans main',
                'Bilan : 7 bon(s), 0 a corriger',
            ],
        )
        self.assertEqual([outil.nom for outil in liste], ['essai'])
        self.assertTrue(liste[0].nouvelle)

    def test_un_depot_sans_outil_passe(self):
        depot = self.depot()
        effacer(depot.dossier / 'outils' / 'essai')
        depot.poser({'outils/README.md': '# Outils\n'})
        self.accepte(depot, ["Aucun outil dans outils/ pour l'instant.", 'Bilan : 1 bon(s), 0 a corriger'])

    def test_deux_outils_sont_controles_l_un_apres_l_autre(self):
        depot = self.depot()
        autre = outil_sain()
        depot.poser({'outils/autre-essai/%s' % chemin: valeur for chemin, valeur in autre.items()})
        self.sceller(depot, 'autre-essai')
        liste = self.accepte(depot, ['Outil autre-essai', 'Outil essai', 'archive autre-essai-1.0.0.zip'])
        self.assertEqual([outil.nom for outil in liste], ['autre-essai', 'essai'])

    def test_le_depot_lui_meme_passe_son_controle(self):
        lignes = []
        rapport = outils.Rapport(lignes.append)
        outils.controler(RACINE, rapport)
        self.assertEqual(rapport.mauvais, 0, '\n'.join(lignes))

    def test_l_avertissement_est_celui_qui_a_ete_arrete(self):
        # Le site garde la meme empreinte pour son propre texte : les deux restent identiques, mot pour mot.
        # Changer l'avertissement se decide, puis se fait ici, sur le site et dans leurs deux bancs d'essai.
        pages = hashlib.sha256(AVERTISSEMENT_DU_SITE.encode('utf-8')).hexdigest()
        self.assertEqual(pages, '1f6970187daada09d5d9b13d9c3e0af47fb3b75921f5941d062f5c9cc54b996b')
        scripts = hashlib.sha256((TEXTES / 'avertissement.txt').read_bytes().replace(b'\r\n', b'\n')).hexdigest()
        self.assertEqual(scripts, 'b094be1265bd9a451abf9854cd8ebf164222d32ea553b5db6451dd393ce4ee10')

    def test_le_readme_du_depot_doit_porter_l_avertissement(self):
        depot = self.depot(lisez_moi='# Depot du banc\n\nSans avertissement.\n')
        self.refuse(depot, 'A CORRIGER  README.md : avertissement de responsabilite absent ou modifie')

    def test_un_fichier_pose_directement_dans_outils_est_refuse(self):
        depot = self.depot()
        depot.poser({'outils/Oubli.ps1': script_powershell(), 'outils/README.md': '# Outils\n'})
        texte = self.refuse(depot, 'A CORRIGER  outils/ ne contient que des dossiers d outils et son README.md')
        self.assertIn("'Oubli.ps1'", texte)


class Manifeste(Banc):
    def refuse_le_manifeste(self, contenu, attendu):
        depot = self.depot({'outil.json': contenu}, sceller=False)
        texte = self.refuse(depot, ['A CORRIGER  manifeste outil.json', attendu])
        self.assertNotIn('archive', texte)

    def test_manifeste_absent(self):
        self.refuse_le_manifeste(None, 'outil.json manque')

    def test_manifeste_illisible(self):
        self.refuse_le_manifeste('{\n  "resume": "sans fin",\n', 'outil.json illisible, ligne')

    def test_manifeste_qui_n_est_pas_un_objet(self):
        self.refuse_le_manifeste('["liste"]\n', 'outil.json doit contenir un objet')

    def test_manifeste_qui_n_est_pas_en_utf_8(self):
        self.refuse_le_manifeste(manifeste().encode('latin-1'), "outil.json n'est pas en UTF-8")

    def test_champ_inconnu(self):
        self.refuse_le_manifeste(manifeste(auteur='quelqu un'), "champ inconnu : 'auteur'")

    def test_champ_manquant(self):
        for champ in outils.CHAMPS:
            with self.subTest(champ):
                self.refuse_le_manifeste(manifeste(**{champ: None}), 'champ manquant : %s' % champ)

    def test_champ_en_double(self):
        double = manifeste().replace('"version": "1.0.0",', '"version": "1.0.0",\n  "version": "1.0.0",', 1)
        self.refuse_le_manifeste(double, 'champ en double : version')

    def test_version_mal_ecrite(self):
        for version in ('1.0', 'v1.0.0', '01.0.0', '1.0.0-beta', 1):
            with self.subTest(version):
                self.refuse_le_manifeste(manifeste(version=version), 'version : trois nombres separes par des points')

    def test_resume_trop_court_ou_sur_plusieurs_lignes(self):
        for resume in ('Trop court.', 'Une phrase assez longue,\nmais sur deux lignes.', 'x' * 201):
            with self.subTest(resume[:12]):
                self.refuse_le_manifeste(manifeste(resume=resume), 'resume : une phrase de 20 a 200 caracteres')

    def test_essai_mal_decrit(self):
        self.refuse_le_manifeste(manifeste(teste_sur=[]), 'teste_sur : au moins un systeme')
        self.refuse_le_manifeste(manifeste(teste_sur='Windows 11'), 'teste_sur : au moins un systeme')
        self.refuse_le_manifeste(manifeste(teste_le='2026-13-40'), "teste_le : la date de l'essai")
        self.refuse_le_manifeste(manifeste(teste_le='le 1er decembre'), "teste_le : la date de l'essai")

    def test_empreinte_mal_ecrite(self):
        for empreinte in ('A' * 64, 'abc', '0' * 63 + 'g'):
            with self.subTest(empreinte[:6]):
                self.refuse_le_manifeste(manifeste(empreinte=empreinte), 'empreinte : 64 caracteres hexadecimaux')

    def test_journal_mal_ecrit(self):
        entree = {'version': '1.0.0', 'date': '2026-12-02', 'note': 'Premiere version.'}
        cas = [
            ([], 'journal : au moins une entree'),
            ([dict(entree, auteur='x')], 'journal, entree 1 : trois champs'),
            ([dict(entree, version='1.0')], 'journal, entree 1 : version mal ecrite'),
            ([dict(entree, date='hier')], 'journal, entree 1 : date mal ecrite'),
            ([dict(entree, note='ok')], 'journal, entree 1 : note trop courte'),
            ([dict(entree, version='1.0.1')], 'journal : la premiere entree doit porter la version 1.0.0'),
            ([entree, dict(entree, version='1.0.0')], 'journal : les versions vont de la plus recente'),
            ([entree, dict(entree, version='1.2.0')], 'journal : les versions vont de la plus recente'),
            ([entree, dict(entree, version='0.9.0', date='2026-12-03')], 'journal : les dates vont de la plus recente'),
        ]
        for journal, attendu in cas:
            with self.subTest(attendu):
                self.refuse_le_manifeste(manifeste(journal=journal), attendu)

    def test_les_versions_se_comparent_par_nombre(self):
        journal = [
            {'version': '1.10.0', 'date': '2026-12-05', 'note': 'Dixieme version mineure.'},
            {'version': '1.9.0', 'date': '2026-12-02', 'note': 'Neuvieme version mineure.'},
        ]
        depot = self.depot(
            {'outil.json': manifeste(version='1.10.0', journal=journal), 'Essai.ps1': script_powershell(version='1.10.0')}
        )
        self.accepte(depot, ['archive essai-1.10.0.zip'])


class Dossier(Banc):
    def test_nom_de_dossier_refuse(self):
        for nom in ('Essai', 'essai_2', 'essai.v2', '-essai', 'essai-'):
            with self.subTest(nom):
                depot = self.depot(nom=nom, sceller=False)
                self.refuse(depot, 'A CORRIGER  nom du dossier : minuscules, chiffres et tirets')

    def test_fichier_au_type_non_admis(self):
        for nom in ('outil.exe', 'cle.reg', 'ancien.vbs', 'Majuscule.PS1', 'archive.zip', 'sans-extension'):
            with self.subTest(nom):
                depot = self.depot({nom: 'contenu\n'}, sceller=False)
                self.refuse(depot, ['A CORRIGER  fichiers', '%s : type de fichier non admis dans un outil' % nom])

    def test_nom_de_fichier_refuse(self):
        noms = ['mon script.ps1', 'pr\u00e9paration.md', '.cache.txt', '-tiret.md', 'notes-.md-']
        if os.name != 'nt':
            # Windows refuse de creer ces fichiers : le cas ne peut se jouer que sur une autre machine.
            noms += ['nul.md', 'COM1.txt', 'point-final.']
        for nom in noms:
            with self.subTest(nom):
                depot = self.depot({nom: 'contenu\n'}, sceller=False)
                self.refuse(depot, ['A CORRIGER  fichiers', 'nom refuse'])

    def test_la_licence_ne_se_pose_pas_dans_l_outil(self):
        depot = self.depot({'LICENSE': LICENCE_D_ESSAI}, sceller=False)
        self.refuse(depot, "LICENSE : l'archive ajoute elle-meme la licence du depot")

    @unittest.skipIf(os.name == 'nt', 'les liens symboliques demandent un droit particulier sous Windows')
    def test_un_lien_ne_se_depose_pas(self):
        depot = self.depot(sceller=False)
        os.symlink('/etc/hostname', depot.dossier / 'outils' / 'essai' / 'lien.txt')
        self.refuse(depot, "'lien.txt' : un lien ne se depose pas")

    def test_fichier_qui_n_est_pas_du_texte(self):
        cas = [
            ('donnees.txt', b'texte\x00binaire\n', 'donnees.txt : fichier binaire, ou texte en UTF-16'),
            ('notes.md', '\ufeff# Notes\n'.encode('utf-8'), "notes.md : marque d'ordre des octets"),
            ('notes.md', 'créé\n'.encode('latin-1'), "notes.md : texte qui n'est pas en UTF-8"),
            ('notes.md', '# Notes\n'.encode('utf-16'), 'notes.md : fichier binaire, ou texte en UTF-16'),
        ]
        for nom, contenu, attendu in cas:
            with self.subTest(attendu):
                self.refuse(self.depot({nom: contenu}, sceller=False), ['A CORRIGER  fichiers', attendu])

    def test_un_script_hors_ascii_est_refuse_un_texte_accentue_passe(self):
        depot = self.depot({'Essai.ps1': script_powershell(suite=("Write-Output 'terminé'",))}, sceller=False)
        self.refuse(depot, 'Essai.ps1 : caractere hors ASCII, ligne(s) 19')
        self.accepte(self.depot({'notes.md': 'Une note accentuée, avec une apostrophe : l’essai.\n'}))

    def test_un_outil_a_au_moins_un_script_et_un_readme(self):
        depot = self.depot({'Essai.ps1': None, 'reglages.json': '{}\n'}, sceller=False)
        self.refuse(depot, 'aucun script (.ps1, .psm1, .cmd, .bat, .sh)')
        self.refuse(self.depot({'README.md': None}, sceller=False), 'README.md manque')

    def test_un_fichier_trop_gros_est_refuse(self):
        depot = self.depot({'gros.txt': 'x' * (outils.TAILLE_MAX + 1)}, sceller=False)
        self.refuse(depot, 'gros.txt : plus de 1048576 octets')

    def test_deux_noms_qui_ne_different_que_par_la_casse(self):
        depot = self.depot({'Notes.md': 'un\n', 'notes.md': 'deux\n'}, sceller=False)
        if len([un for un in (depot.dossier / 'outils' / 'essai').iterdir() if un.name.lower() == 'notes.md']) < 2:
            self.skipTest('ce disque ne distingue pas les majuscules des minuscules')
        self.refuse(depot, 'Notes.md et notes.md ne different que par la casse')

    def test_un_sous_dossier_part_dans_l_archive(self):
        depot = self.depot({'modeles/exemple.csv': 'nom;valeur\n'})
        self.accepte(depot, ['3 fichier(s), dont 1 script(s)'])
        with zipfile.ZipFile(io.BytesIO(self.archive(depot))) as archive:
            self.assertIn('essai-1.0.0/modeles/exemple.csv', archive.namelist())


class EnTete(Banc):
    def test_chaque_rubrique_est_exigee(self):
        for rubrique, _ in RUBRIQUES:
            with self.subTest(rubrique):
                depot = self.depot({'Essai.ps1': script_powershell(sans=(rubrique,))})
                self.refuse(
                    depot,
                    ['A CORRIGER  en-tete de Essai.ps1', 'rubrique(s) absente(s) de l en-tete : %s' % rubrique],
                )

    def test_la_version_de_l_en_tete_est_celle_du_manifeste(self):
        depot = self.depot({'Essai.ps1': script_powershell(version='1.0.1')})
        self.refuse(depot, 'l en-tete annonce la version 1.0.1, le manifeste la version 1.0.0')

    def test_l_avertissement_est_exige_mot_pour_mot(self):
        modifie = list(AVERTISSEMENT)
        modifie[1] = modifie[1].replace('sans garantie', 'avec garantie')
        desordre = [AVERTISSEMENT[0], AVERTISSEMENT[2], AVERTISSEMENT[1]] + AVERTISSEMENT[3:]
        cas = [
            ('absent', []),
            ('une ligne modifiee', modifie),
            ('une ligne en moins', AVERTISSEMENT[:-1]),
            ('lignes dans le desordre', desordre),
        ]
        for nom, avertissement in cas:
            with self.subTest(nom):
                depot = self.depot({'Essai.ps1': script_powershell(avertissement=avertissement)})
                self.refuse(depot, 'avertissement de responsabilite absent ou modifie')

    def test_l_avertissement_se_place_dans_l_en_tete(self):
        loin = ['# ligne %d' % rang for rang in range(1, 75)]
        depot = self.depot({'Essai.ps1': script_powershell(avant=loin)})
        self.refuse(depot, ['rubrique(s) absente(s)', 'avertissement de responsabilite absent ou modifie'])

    def test_chaque_langage_a_sa_marque_de_commentaire(self):
        cas = {
            'Essai.cmd': '@echo off\r\n' + '\r\n'.join(en_tete(marque='REM ')) + '\r\necho essai\r\n',
            'Essai.bat': '@echo off\r\n' + '\r\n'.join(en_tete(marque=':: ')) + '\r\necho essai\r\n',
            'essai.sh': '#!/usr/bin/env bash\n' + '\n'.join(en_tete()) + '\nset -u\necho essai\n',
            'Essai.psm1': '<#\n' + '\n'.join(en_tete(marque='    ')) + '\n#>\nfunction Get-Essai { }\n',
        }
        for nom, contenu in cas.items():
            with self.subTest(nom):
                depot = self.depot({nom: contenu})
                self.accepte(depot, ['en-tete de %s : rubriques, version et avertissement' % nom])

    def test_chaque_script_d_un_outil_porte_son_en_tete(self):
        depot = self.depot({'Lancer.cmd': '@echo off\r\npowershell.exe -File "%~dp0Essai.ps1"\r\n'})
        self.refuse(depot, ['A CORRIGER  en-tete de Lancer.cmd', 'OK          en-tete de Essai.ps1'])


class ValeursReelles(Banc):
    def avec(self, ligne, fichier='README.md'):
        if fichier == 'README.md':
            return self.depot({'README.md': '# Essai\n\n' + ligne + '\n'})
        return self.depot({fichier: script_powershell(suite=(ligne,))})

    def test_les_valeurs_d_exemple_passent(self):
        admises = [
            'Adresses : 10.71.10.11, 10.71.99.12/24, 192.0.2.11, 198.51.100.12/24, 203.0.113.1:8006.',
            'Boucle locale 127.0.0.1, masque 255.255.255.0, toutes les adresses 0.0.0.0, lien local 169.254.10.20.',
            'IPv6 : 2001:db8::11, fe80::1, ::1 et ::.',
            'Resolveurs publics : 1.1.1.1 et 9.9.9.9.',
            'Versions : 10.0.26100.1, 7.10.50.300 et 9.4.0.030 ; heure 12:30:45.',
            'Adresse MAC 00:00:5e:00:53:01 ou 00-00-5E-00-53-AF ; diffusion FF:FF:FF:FF:FF:FF.',
            'Identifiant 00000000-0000-0000-0000-000000000000, ou <identifiant-du-tenant>.',
            'Comptes admin@example.com, utilisateur@labo.test et contact@grimoire-it.fr.',
        ]
        self.accepte(self.depot({'README.md': '# Essai\n\n' + '\n'.join(admises) + '\n'}))
        code = [
            '$nom = [System.Net.Dns]::GetHostName()',
            '$e = [Math]::E',
            '$compte = "$env:USERNAME@$env:USERDNSDOMAIN"',
            '$tranche = $texte.Substring(0, 2)',
            '$adresse = "{0}:{1}:{2}" -f 1, 2, 3',
        ]
        self.accepte(self.depot({'Essai.ps1': script_powershell(suite=code)}))

    def test_chaque_valeur_reelle_est_signalee_sans_etre_recopiee(self):
        cas = [
            ('Le serveur repond sur 198.18.0.1.', '198.18.0.1', outils.GENRES['ipv4']),
            ('ping -c 1 192.168.1.10', '192.168.1.10', outils.GENRES['ipv4']),
            ('Lien direct en 10.72.0.11.', '10.72.0.11', outils.GENRES['ipv4']),
            ('Le noeud ecoute sur fd00:1234::11.', 'fd00:1234::11', outils.GENRES['ipv6']),
            ('Carte reseau 3C:52:82:1A:2B:3C.', '3C:52:82:1A:2B:3C', outils.GENRES['mac']),
            ('Tenant 5b1c2d3e-4f60-4718-8a9b-0c1d2e3f4a5b.', '5b1c2d3e-4f60', outils.GENRES['guid']),
            ('Ecrire a prenom.nom@entreprise-reelle.fr.', 'entreprise-reelle', outils.GENRES['courriel']),
            ('Ecrire a admin@exemple.fr.', 'admin@exemple.fr', outils.GENRES['domaine']),
        ]
        for ligne, valeur, genre in cas:
            with self.subTest(valeur):
                texte = self.refuse(self.avec(ligne), ['A CORRIGER  valeurs reelles', 'README.md, ligne 3 : ' + genre])
                self.assertNotIn(valeur, texte)

    def test_une_valeur_reelle_est_vue_dans_un_script_et_dans_le_manifeste(self):
        depot = self.avec("$serveur = '192.168.1.10'", fichier='Essai.ps1')
        self.refuse(depot, 'Essai.ps1, ligne 19 : ' + outils.GENRES['ipv4'])
        depot = self.depot({'outil.json': manifeste(teste_sur=['Serveur 192.168.1.10, Windows Server 2022'])})
        self.refuse(depot, 'outil.json, ligne ')

    def test_la_mention_faux_positif_leve_le_signalement(self):
        ligne = "$client = 'd3590ed6-52b3-4102-aeff-aad2292ab01c'  # controle-depot: faux positif"
        self.accepte(self.avec(ligne, fichier='Essai.ps1'))

    def test_une_ligne_peut_porter_plusieurs_genres(self):
        depot = self.avec('Serveur 192.168.1.10, carte 3C:52:82:1A:2B:3C.')
        texte = self.refuse(depot, [outils.GENRES['ipv4'], outils.GENRES['mac']])
        self.assertEqual(texte.count('README.md, ligne 3'), 2)


class Archive(Banc):
    def lire(self, octets):
        return zipfile.ZipFile(io.BytesIO(octets))

    def test_l_archive_de_l_outil_sain_a_toujours_la_meme_empreinte(self):
        depot = self.depot()
        _, texte, liste = self.controler(depot)
        self.assertIsNotNone(liste[0].archive, texte)
        # Pour verifier et ouvrir cette archive avec les outils d'un autre systeme : voir le flux de controles.
        cible = os.environ.get('DOSSIER_DE_L_ARCHIVE_D_ESSAI')
        if cible:
            outils.ecrire_l_archive(liste[0], Path(cible))
            notes = outils.notes_de_publication(depot.dossier, liste[0])
            (Path(cible) / 'notes.md').write_bytes(notes.encode('utf-8'))
        self.assertEqual(liste[0].empreinte, EMPREINTE_DE_L_OUTIL_SAIN)

    def test_contenu_de_l_archive(self):
        depot = self.depot(
            {
                'essai.sh': '#!/usr/bin/env bash\r\n' + '\r\n'.join(en_tete()) + '\r\necho essai\r\n',
                'Essai.cmd': '@echo off\n' + '\n'.join(en_tete(marque='REM ')) + '\necho essai\n',
            }
        )
        with self.lire(self.archive(depot)) as archive:
            self.assertIsNone(archive.testzip())
            noms = archive.namelist()
            self.assertEqual(
                noms,
                [
                    'essai-1.0.0/Essai.cmd',
                    'essai-1.0.0/Essai.ps1',
                    'essai-1.0.0/LICENSE',
                    'essai-1.0.0/README.md',
                    'essai-1.0.0/essai.sh',
                ],
            )
            self.assertNotIn('essai-1.0.0/outil.json', noms)
            for entree in archive.infolist():
                self.assertEqual(entree.compress_type, zipfile.ZIP_STORED)
                self.assertEqual(entree.date_time, (2026, 12, 2, 0, 0, 0))
                droits = 0o100755 if entree.filename.endswith('.sh') else 0o100644
                self.assertEqual(entree.external_attr >> 16, droits, entree.filename)
            # Fins de ligne : celles de la machine de destination, quelles que soient celles du depot.
            self.assertIn(b"\r\nWrite-Output 'essai'\r\n", archive.read('essai-1.0.0/Essai.ps1'))
            self.assertNotIn(b'\r', archive.read('essai-1.0.0/Essai.ps1').replace(b'\r\n', b''))
            self.assertIn(b'\r\necho essai\r\n', archive.read('essai-1.0.0/Essai.cmd'))
            self.assertNotIn(b'\r', archive.read('essai-1.0.0/essai.sh'))
            self.assertNotIn(b'\r', archive.read('essai-1.0.0/README.md'))
            self.assertEqual(archive.read('essai-1.0.0/LICENSE'), LICENCE_D_ESSAI.encode('ascii'))

    def test_l_empreinte_ne_depend_ni_des_fins_de_ligne_du_depot_ni_des_dates_des_fichiers(self):
        reference = outils.empreinte_de(self.archive(self.depot()))
        windows = {chemin: valeur.replace('\n', '\r\n') for chemin, valeur in outil_sain().items()}
        depot = self.depot(windows)
        depot.poser({'LICENSE': LICENCE_D_ESSAI.replace('\n', '\r\n')})
        self.sceller(depot)
        os.utime(depot.dossier / 'outils' / 'essai' / 'Essai.ps1', (86400 * 365, 86400 * 365))
        self.assertEqual(outils.empreinte_de(self.archive(depot)), reference)

    def test_l_empreinte_change_avec_le_contenu_la_version_et_la_licence(self):
        reference = outils.empreinte_de(self.archive(self.depot()))
        autre_contenu = self.depot({'README.md': '# Essai\n\nAutre texte.\n'})
        self.assertNotEqual(outils.empreinte_de(self.archive(autre_contenu)), reference)
        autre_licence = self.depot()
        autre_licence.poser({'LICENSE': LICENCE_D_ESSAI + 'Une ligne de plus.\n'})
        self.assertNotEqual(outils.empreinte_de(self.archive(autre_licence)), reference)
        journal = [{'version': '1.0.0', 'date': '2026-12-03', 'note': 'Premiere version.'}]
        autre_date = self.depot({'outil.json': manifeste(journal=journal)})
        self.assertNotEqual(outils.empreinte_de(self.archive(autre_date)), reference)

    @unittest.skipUnless(trouver('unzip'), 'unzip manque sur cette machine')
    def test_l_archive_s_ouvre_avec_unzip(self):
        depot = self.depot()
        sortie = Path(tempfile.mkdtemp(prefix='grimoire-archive-'))
        self.addCleanup(effacer, sortie)
        code, texte = self.commande(depot, 'construire', 'essai', '--sortie', str(sortie))
        self.assertEqual(code, 0, texte)
        code, texte = executer(['unzip', '-t', sortie / 'essai-1.0.0.zip'], sortie)
        self.assertEqual(code, 0, texte)
        self.assertIn('No errors detected', texte)
        code, texte = executer(['unzip', '-q', sortie / 'essai-1.0.0.zip', '-d', sortie / 'ouvert'], sortie)
        self.assertEqual(code, 0, texte)
        self.assertTrue((sortie / 'ouvert' / 'essai-1.0.0' / 'Essai.ps1').is_file())

    def test_une_empreinte_fausse_est_refusee_et_la_commande_dit_comment_l_inscrire(self):
        depot = self.depot(sceller=False)
        texte = self.refuse(
            depot,
            [
                "A CORRIGER  empreinte : le manifeste n'annonce pas celle de l'archive",
                'pour l inscrire : python3 controle/outils.py empreinte essai --ecrire',
            ],
        )
        self.assertIn('archive essai-1.0.0.zip : ', texte)

    def test_la_commande_empreinte_inscrit_la_valeur_sans_toucher_au_reste(self):
        depot = self.depot(sceller=False)
        chemin = depot.dossier / 'outils' / 'essai' / 'outil.json'
        avant = chemin.read_text(encoding='utf-8')
        code, sortie = self.commande(depot, 'empreinte', 'essai')
        self.assertEqual(code, 0, sortie)
        empreinte = sortie.strip()
        self.assertRegex(empreinte, r'^[a-f0-9]{64}$')
        self.assertEqual(chemin.read_text(encoding='utf-8'), avant, 'sans --ecrire, rien ne change')
        code, sortie = self.commande(depot, 'empreinte', 'essai', '--ecrire')
        self.assertEqual(code, 0, sortie)
        self.assertEqual(chemin.read_text(encoding='utf-8'), avant.replace('0' * 64, empreinte))
        self.accepte(depot)

    def test_les_fins_de_ligne_de_l_archive_sont_celles_de_gitattributes(self):
        regles = (RACINE / '.gitattributes').read_text(encoding='utf-8')
        for ext in outils.FIN_DE_LIGNE_WINDOWS:
            self.assertIn('*%s text eol=crlf' % ext, regles)
        for ext in outils.SCRIPTS + outils.ACCOMPAGNEMENT:
            if ext not in outils.FIN_DE_LIGNE_WINDOWS:
                self.assertIn('*%s text eol=lf' % ext, regles)


class Versions(Banc):
    def publier(self, depot, version='1.0.0'):
        depot.commit('version %s' % version)
        depot.etiqueter('essai-v%s' % version)

    def suivante(self, depot, version, date, **fichiers):
        journal = [
            {'version': version, 'date': date, 'note': 'Version suivante.'},
            {'version': '1.0.0', 'date': '2026-12-02', 'note': 'Première version.'},
        ]
        contenu = {'outil.json': manifeste(version=version, journal=journal), 'Essai.ps1': script_powershell(version=version)}
        contenu.update(fichiers)
        depot.poser({'outils/essai/%s' % chemin: valeur for chemin, valeur in contenu.items()})
        self.sceller(depot)

    def test_une_version_publiee_et_inchangee_passe(self):
        depot = self.depot()
        self.publier(depot)
        liste = self.accepte(depot, ['OK          version 1.0.0 : deja publiee, archive inchangee'])
        self.assertFalse(liste[0].nouvelle)

    def test_une_version_publiee_ne_se_modifie_plus(self):
        depot = self.depot()
        self.publier(depot)
        depot.poser({'outils/essai/Essai.ps1': script_powershell(suite=("Write-Output 'essai modifie'",))})
        self.sceller(depot)
        self.refuse(
            depot,
            [
                'A CORRIGER  version 1.0.0 deja publiee : son archive ne se modifie plus',
                'toute modification des fichiers demande une nouvelle version',
            ],
        )

    def test_la_licence_du_depot_fait_partie_de_l_archive_publiee(self):
        depot = self.depot()
        self.publier(depot)
        depot.poser({'LICENSE': LICENCE_D_ESSAI + 'Une ligne de plus.\n'})
        self.sceller(depot)
        self.refuse(depot, 'A CORRIGER  version 1.0.0 deja publiee : son archive ne se modifie plus')

    def test_le_manifeste_d_une_version_publiee_peut_etre_complete(self):
        depot = self.depot()
        self.publier(depot)
        depot.poser(
            {'outils/essai/outil.json': manifeste(teste_sur=['Windows 11 24H2', 'Windows 10 22H2'], teste_le='2026-12-10')}
        )
        self.sceller(depot)
        self.accepte(depot, ['OK          version 1.0.0 : deja publiee, archive inchangee'])

    def test_une_version_suivante_est_nouvelle(self):
        depot = self.depot()
        self.publier(depot)
        self.suivante(depot, '1.1.0', '2026-12-09')
        liste = self.accepte(depot, ['OK          version 1.1.0 : nouvelle, publiee des la fusion dans main'])
        self.assertTrue(liste[0].nouvelle)

    def test_une_version_ne_revient_pas_en_arriere(self):
        depot = self.depot()
        self.publier(depot)
        self.suivante(depot, '1.1.0', '2026-12-09')
        self.publier(depot, '1.1.0')
        journal = [{'version': '1.0.5', 'date': '2026-12-10', 'note': 'Retour en arriere.'}]
        depot.poser(
            {
                'outils/essai/outil.json': manifeste(version='1.0.5', journal=journal),
                'outils/essai/Essai.ps1': script_powershell(version='1.0.5'),
            }
        )
        self.sceller(depot)
        self.refuse(
            depot,
            [
                'A CORRIGER  journal : version(s) publiee(s) absente(s) : 1.0.0, 1.1.0',
                'A CORRIGER  version 1.0.5 : inferieure a la derniere version publiee, 1.1.0',
            ],
            nombre=2,
        )

    def test_les_etiquettes_d_un_autre_outil_ne_comptent_pas(self):
        depot = self.depot()
        depot.commit('depart')
        depot.etiqueter('essai-bis-v9.0.0')
        depot.etiqueter('essai-v-brouillon')
        liste = self.accepte(depot, ['version 1.0.0 : nouvelle'])
        self.assertTrue(liste[0].nouvelle)


class Commandes(Banc):
    def lancer(self, depot, *arguments, dossier=None):
        return executer([sys.executable, SCRIPT, '--racine', depot.dossier] + list(arguments), dossier or depot.dossier)

    def test_controler_rend_0_puis_1(self):
        depot = self.depot()
        code, sortie = self.lancer(depot, 'controler')
        self.assertEqual(code, 0, sortie)
        self.assertIn('Bilan : 7 bon(s), 0 a corriger', sortie)
        depot.poser({'outils/essai/README.md': '# Essai\n\nServeur 192.168.1.10.\n'})
        code, sortie = self.lancer(depot, 'controler')
        self.assertEqual(code, 1, sortie)
        self.assertIn('2 a corriger', sortie)

    def test_hors_d_un_depot_git_le_script_s_arrete_avec_le_code_2(self):
        depot = self.depot()
        effacer(depot.dossier / '.git')
        code, sortie = executer(
            [sys.executable, SCRIPT, '--racine', depot.dossier, 'controler'],
            depot.dossier,
            {'GIT_CEILING_DIRECTORIES': str(depot.dossier.parent)},
        )
        self.assertEqual(code, 2, sortie)
        self.assertIn('copie du depot Git', sortie)

    def test_une_copie_partielle_du_depot_est_refusee(self):
        source = self.depot()
        source.commit('un')
        source.poser({'notes.txt': 'deux\n'})
        source.commit('deux')
        copie = Path(tempfile.mkdtemp(prefix='grimoire-copie-'))
        self.addCleanup(effacer, copie)
        code, sortie = executer(['git', 'clone', '-q', '--depth', '1', source.dossier.as_uri(), copie / 'depot'], copie)
        self.assertEqual(code, 0, sortie)
        code, sortie = executer([sys.executable, SCRIPT, '--racine', copie / 'depot', 'controler'], copie)
        self.assertEqual(code, 2, sortie)
        self.assertIn('Copie partielle du depot', sortie)

    def test_construire_ecrit_l_archive_et_son_empreinte(self):
        depot = self.depot()
        sortie = depot.dossier / 'sortie'
        code, texte = self.lancer(depot, 'construire', 'essai', '--sortie', sortie)
        self.assertEqual(code, 0, texte)
        octets = (sortie / 'essai-1.0.0.zip').read_bytes()
        empreinte = outils.empreinte_de(octets)
        self.assertEqual((sortie / 'essai-1.0.0.zip.sha256').read_bytes(), ('%s  essai-1.0.0.zip\n' % empreinte).encode())
        self.assertIn(empreinte, texte)

    def test_construire_refuse_un_outil_a_corriger_ou_absent(self):
        depot = self.depot({'Essai.ps1': script_powershell(avertissement=[])})
        sortie = depot.dossier / 'sortie'
        code, texte = self.lancer(depot, 'construire', 'essai', '--sortie', sortie)
        self.assertEqual(code, 1, texte)
        self.assertIn('Archive non ecrite', texte)
        self.assertFalse(sortie.exists())
        code, texte = self.lancer(depot, 'construire', 'inconnu', '--sortie', sortie)
        self.assertEqual(code, 2, texte)
        self.assertIn('Aucun dossier outils/inconnu', texte)

    def preparer(self):
        """Deux outils, dont un deja publie ; renvoie le lot de l'autre et le texte de sa publication."""
        depot = self.depot()
        autre = outil_sain()
        depot.poser({'outils/deja-publie/%s' % chemin: valeur for chemin, valeur in autre.items()})
        self.sceller(depot, 'deja-publie')
        depot.commit('depart')
        depot.etiqueter('deja-publie-v1.0.0')
        sortie = depot.dossier.parent / (depot.dossier.name + '-publication')
        self.addCleanup(effacer, sortie)
        code, texte = self.lancer(depot, 'preparer-publication', '--sortie', sortie)
        self.assertEqual(code, 0, texte)
        self.assertIn('A publier : essai-v1.0.0', texte)
        self.assertEqual((sortie / 'a-publier.txt').read_bytes(), b'essai-v1.0.0\n')
        self.assertEqual(sorted(un.name for un in sortie.iterdir()), ['a-publier.txt', 'essai-v1.0.0'])
        dossier = sortie / 'essai-v1.0.0'
        return dossier, (dossier / 'notes.md').read_text(encoding='utf-8')

    def test_preparer_publication_ecrit_ce_qui_part_pour_chaque_version_nouvelle(self):
        dossier, notes = self.preparer()
        self.assertEqual(
            sorted(un.name for un in dossier.iterdir()),
            ['essai-1.0.0.zip', 'essai-1.0.0.zip.sha256', 'notes.md', 'titre.txt'],
        )
        empreinte = outils.empreinte_de((dossier / 'essai-1.0.0.zip').read_bytes())
        self.assertEqual((dossier / 'titre.txt').read_bytes(), b'essai 1.0.0\n')
        for attendu in (
            "Outil d'essai du banc : il affiche une ligne et ne modifie rien.",
            '**Version 1.0.0**, du 2026-12-02. Première version.',
            'Windows 11 24H2, Windows PowerShell 5.1 (essai du 2026-12-01)',
            '`essai-1.0.0.zip`',
            'Empreinte SHA-256 : `%s`' % empreinte,
            '(Get-FileHash -Algorithm SHA256 ".\\essai-1.0.0.zip").Hash -eq "%s"' % empreinte,
            'echo "%s  essai-1.0.0.zip" | sha256sum -c -' % empreinte,
            'La commande doit r\u00e9pondre `essai-1.0.0.zip: OK`.',
            AVERTISSEMENT_DU_SITE,
        ):
            self.assertIn(attendu, notes)
        self.assertNotIn('{', notes)
        self.assertNotIn('}', notes)

    def test_une_accolade_du_manifeste_n_est_pas_prise_pour_un_champ(self):
        depot = self.depot({'outil.json': manifeste(resume='Outil d essai : il affiche {empreinte} et {archive}.')})
        sortie = depot.dossier.parent / (depot.dossier.name + '-publication')
        self.addCleanup(effacer, sortie)
        code, texte = self.lancer(depot, 'preparer-publication', '--sortie', sortie)
        self.assertEqual(code, 0, texte)
        notes = (sortie / 'essai-v1.0.0' / 'notes.md').read_text(encoding='utf-8')
        self.assertTrue(notes.startswith('Outil d essai : il affiche {empreinte} et {archive}.\n'), notes[:120])

    @unittest.skipIf(os.name == 'nt' or not trouver('sha256sum'), 'sha256sum manque, ou la machine est sous Windows')
    def test_les_commandes_de_verification_donnees_au_lecteur_repondent_ok(self):
        dossier, notes = self.preparer()
        commande = next(ligne for ligne in notes.splitlines() if ligne.startswith('echo "'))
        code, texte = executer(['bash', '-c', commande], dossier)
        self.assertEqual((code, texte.strip()), (0, 'essai-1.0.0.zip: OK'))
        code, texte = executer(['sha256sum', '-c', 'essai-1.0.0.zip.sha256'], dossier)
        self.assertEqual((code, texte.strip()), (0, 'essai-1.0.0.zip: OK'))
        # Un seul octet change : la meme commande doit le dire.
        archive = dossier / 'essai-1.0.0.zip'
        octets = bytearray(archive.read_bytes())
        octets[40] ^= 0x01
        archive.write_bytes(bytes(octets))
        code, texte = executer(['bash', '-c', commande], dossier)
        self.assertEqual(code, 1, texte)
        self.assertIn('essai-1.0.0.zip: FAILED', texte)

    def test_preparer_publication_ne_publie_rien_s_il_reste_a_corriger(self):
        depot = self.depot({'Essai.ps1': script_powershell(avertissement=[])})
        sortie = depot.dossier.parent / (depot.dossier.name + '-publication')
        self.addCleanup(effacer, sortie)
        code, texte = self.lancer(depot, 'preparer-publication', '--sortie', sortie)
        self.assertEqual(code, 1, texte)
        self.assertIn('Rien ne sera publie', texte)
        self.assertEqual((sortie / 'a-publier.txt').read_bytes(), b'')
        self.assertEqual([un.name for un in sortie.iterdir()], ['a-publier.txt'])

    def test_preparer_publication_ne_republie_pas_une_version(self):
        depot = self.depot()
        depot.commit('depart')
        depot.etiqueter('essai-v1.0.0')
        sortie = depot.dossier.parent / (depot.dossier.name + '-publication')
        self.addCleanup(effacer, sortie)
        code, texte = self.lancer(depot, 'preparer-publication', '--sortie', sortie)
        self.assertEqual(code, 0, texte)
        self.assertIn('Rien a publier', texte)
        self.assertEqual((sortie / 'a-publier.txt').read_bytes(), b'')


FAUX_GH = """#!/usr/bin/env bash
# Faux gh du banc : il note ses arguments et ce qu'il lit sur son entree, puis rend le code demande.
{
    printf 'APPEL\\n'
    for argument in "$@"; do
        printf '%s\\n' "$argument"
    done
    printf 'ENTREE=%s\\n' "$(cat | wc -c | tr -d ' ')"
} >>"$JOURNAL_DU_FAUX_GH"
exit "${CODE_DU_FAUX_GH:-0}"
"""


@unittest.skipIf(os.name == 'nt' or not trouver('bash'), 'bash manque, ou la machine est sous Windows')
class Publication(Banc):
    COMMIT = '0123456789abcdef0123456789abcdef01234567'

    def preparer(self, depot):
        """Le dossier prepare par preparer-publication, et l'environnement d'un faux gh."""
        sortie = Path(tempfile.mkdtemp(prefix='grimoire-publication-'))
        self.addCleanup(effacer, sortie)
        code, texte = self.commande(depot, 'preparer-publication', '--sortie', str(sortie / 'lots'))
        self.assertEqual(code, 0, texte)
        commandes = sortie / 'commandes'
        commandes.mkdir()
        (commandes / 'gh').write_text(FAUX_GH, encoding='ascii')
        os.chmod(commandes / 'gh', 0o755)
        env = {
            'PATH': '%s%s%s' % (commandes, os.pathsep, os.environ['PATH']),
            'JOURNAL_DU_FAUX_GH': str(sortie / 'journal.txt'),
            'GITHUB_SHA': self.COMMIT,
        }
        return sortie, env

    def publier(self, sortie, env, dossier='lots'):
        return executer(['bash', RACINE / 'controle' / 'publier.sh', sortie / dossier], sortie, env)

    def appels(self, sortie):
        journal = sortie / 'journal.txt'
        if not journal.exists():
            return []
        return [bloc.strip().split('\n') for bloc in journal.read_text(encoding='utf-8').split('APPEL\n') if bloc.strip()]

    def test_chaque_version_nouvelle_est_publiee_avec_son_archive_et_son_empreinte(self):
        depot = self.depot()
        depot.poser({'outils/autre-essai/%s' % chemin: valeur for chemin, valeur in outil_sain().items()})
        self.sceller(depot, 'autre-essai')
        sortie, env = self.preparer(depot)
        code, texte = self.publier(sortie, env)
        self.assertEqual(code, 0, texte)
        self.assertIn('OK          autre-essai-v1.0.0 : publie', texte)
        self.assertIn('OK          essai-v1.0.0 : publie', texte)
        self.assertIn('Bilan : 2 version(s) publiee(s)', texte)
        lots = sortie / 'lots'
        attendus = [
            [
                'release',
                'create',
                etiquette,
                '--target',
                self.COMMIT,
                '--title',
                '%s 1.0.0' % nom,
                '--notes-file',
                str(lots / etiquette / 'notes.md'),
                str(lots / etiquette / ('%s-1.0.0.zip' % nom)),
                str(lots / etiquette / ('%s-1.0.0.zip.sha256' % nom)),
                # Le faux gh lit son entree : fermee, elle ne lui donne rien, et la liste reste a la boucle.
                'ENTREE=0',
            ]
            for nom, etiquette in (('autre-essai', 'autre-essai-v1.0.0'), ('essai', 'essai-v1.0.0'))
        ]
        self.assertEqual(self.appels(sortie), attendus)

    def test_rien_a_publier(self):
        depot = self.depot()
        depot.commit('depart')
        depot.etiqueter('essai-v1.0.0')
        sortie, env = self.preparer(depot)
        code, texte = self.publier(sortie, env)
        self.assertEqual(code, 0, texte)
        self.assertIn('Bilan : 0 version(s) publiee(s)', texte)
        self.assertEqual(self.appels(sortie), [])

    def test_un_echec_de_github_arrete_la_publication(self):
        depot = self.depot()
        depot.poser({'outils/autre-essai/%s' % chemin: valeur for chemin, valeur in outil_sain().items()})
        self.sceller(depot, 'autre-essai')
        sortie, env = self.preparer(depot)
        env['CODE_DU_FAUX_GH'] = '1'
        code, texte = self.publier(sortie, env)
        self.assertEqual(code, 1, texte)
        self.assertIn('A CORRIGER  autre-essai-v1.0.0 : la publication a echoue', texte)
        self.assertNotIn('essai-v1.0.0 : publie', texte)
        self.assertEqual(len(self.appels(sortie)), 1)

    def test_sans_dossier_prepare_ou_sans_commit_le_script_s_arrete_avec_le_code_2(self):
        sortie, env = self.preparer(self.depot())
        code, texte = self.publier(sortie, env, dossier='absent')
        self.assertEqual(code, 2, texte)
        self.assertIn('Usage : bash controle/publier.sh', texte)
        del env['GITHUB_SHA']
        code, texte = self.publier(sortie, dict(env, GITHUB_SHA=''))
        self.assertEqual(code, 2, texte)
        self.assertIn('GITHUB_SHA manque', texte)
        self.assertEqual(self.appels(sortie), [])


if __name__ == '__main__':
    unittest.main()
