# Banc d'essai de controle/controle-depot.sh.
#
# Les faux secrets sont assembles ici morceau par morceau : ecrits d'un seul tenant, ils feraient
# echouer le controle du depot sur ce fichier.
#
# Lancement : python3 -m unittest discover -s tests. Il faut bash et git. Sans shellcheck, le cas
# qui en depend est saute. Sous Windows, ce banc est saute en entier.

import os
import unittest

from banc import RACINE, Depot, executer, trouver

CHEMIN = 'controle/controle-depot.sh'
SCRIPT = (RACINE / CHEMIN).read_bytes()

BASH = trouver('bash')
SHELLCHECK = trouver('shellcheck')
IMPOSSIBLE = os.name == 'nt' or not BASH or not trouver('git')

SHELL_SAIN = '#!/usr/bin/env bash\nset -u\necho "bonjour"\n'
POWERSHELL_SAIN = 'Write-Host "bonjour"\r\n'

LETTRES = 'a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8s9T0'  # 40 caracteres
HEXA = '0123456789abcdef' * 4  # 64 caracteres
VALEUR = 'Tr0ub4dor-3xemple'  # un mot de passe d'essai, jamais ecrit entre guillemets ici

# Chaque forme reconnue : son nom et la ligne qui doit la declencher.
FORMES = [
    ('une cle privee OpenSSH', '-----BEGIN OPENSSH' + ' PRIVATE KEY-----'),
    ('une cle privee RSA', '-----BEGIN RSA' + ' PRIVATE KEY-----'),
    ('une cle privee PGP', '-----BEGIN PGP' + ' PRIVATE KEY BLOCK-----'),
    ('une cle privee de PuTTY', 'PuTTY-User-Key-File' + '-3: ssh-ed25519'),
    ('un jeton GitHub personnel', 'ghp' + '_' + LETTRES[:36]),
    ("un jeton GitHub d'application", 'ghs' + '_' + LETTRES[:36]),
    ('un jeton GitHub a acces limite', 'github' + '_pat_' + LETTRES[:22] + '_' + LETTRES + LETTRES[:19]),
    ("une cle d'API Anthropic", 'sk' + '-ant-api03-' + LETTRES),
    ('une cle AWS', 'AKIA' + 'IOSFODNN7EXAMPLE'),
    ('une cle Google', 'AIza' + LETTRES[:35]),
    ('un jeton Slack', 'xoxb' + '-123456789012-' + LETTRES[:24]),
    ('une cle Brevo', 'xkeysib' + '-' + HEXA),
    ('une cle Stripe', 'sk_live' + '_' + LETTRES[:24]),
    ('un jeton JWT', 'eyJ' + LETTRES[:20] + '.eyJ' + LETTRES[:30] + '.' + LETTRES[:30]),
    ('une adresse avec mot de passe', 'https://deploiement:' + VALEUR + '@depot.example.invalid/site.git'),
    ('un mot de passe dans un script shell', 'PASSWORD=' + '"' + VALEUR + '"'),
    ('un mot de passe en JSON', '"password"' + ': "' + VALEUR + '"'),
    ('un mot de passe en YAML', 'mot_de_passe:' + " '" + VALEUR + "'"),
    ('un mot de passe en PowerShell', '$mdp =' + ' "' + VALEUR + '"'),
    ("une cle d'API dans un fichier de reglages", 'API_KEY=' + '"' + LETTRES[:32] + '"'),
    ("un secret d'application", 'client_secret =' + ' "' + LETTRES[:32] + '"'),
    ('un jeton entre guillemets', 'token:' + ' "' + LETTRES[:32] + '"'),
    (
        'un mot de passe passe a ConvertTo-SecureString',
        'ConvertTo-SecureString' + ' "' + VALEUR + '" -AsPlainText -Force',
    ),
]


def forme(nom):
    return next(ligne for libelle, ligne in FORMES if libelle == nom)


JETON = forme('un jeton GitHub personnel')
MOT_DE_PASSE = forme('un mot de passe dans un script shell')

# Ce qui ressemble a un secret sans en etre un.
INNOCENTS = [
    'PASSWORD=' + '"$MOT_DE_PASSE_DU_SERVICE"',
    'token:' + ' "${{ secrets.JETON_DU_DEPOT }}"',
    'mot_de_passe:' + ' "<mot-de-passe>"',
    'password:' + ' "court"',
    'ConvertTo-SecureString $mdp -AsPlainText -Force',
    'ConvertTo-SecureString' + ' "<mot-de-passe>" -AsPlainText -Force',
    'https://utilisateur:' + '<mot-de-passe>@serveur.example.invalid/',
    'https://serveur.example.invalid:8443/chemin@version',
    'ssh://git@depot.example.invalid/outils.git',
    'git@depot.example.invalid:exemple/outils.git',
    'Le mot de passe se change dans les réglages du compte.',
    '<span class="token comment">un commentaire</span>',
    'powershell.exe -ExecutionPolicy Bypass -File ".\\script.ps1"',
    'Jeton : à créer par le mainteneur, jamais transmis.',
]


@unittest.skipIf(IMPOSSIBLE, 'bash ou git manque, ou la machine est sous Windows')
class ControleDuDepot(unittest.TestCase):
    maxDiff = None

    def depot(self, fichiers, avec_git=True):
        depot = Depot(avec_git)
        depot.__enter__()
        self.addCleanup(depot.__exit__)
        depot.poser({CHEMIN: SCRIPT})
        depot.poser(fichiers)
        return depot

    def controler(self, depot, env=None, depuis='.'):
        dossier = depot.dossier / depuis
        return executer([BASH, os.path.relpath(depot.dossier / CHEMIN, dossier)], dossier, env)

    def attendu(self, resultat, code, contient=(), absent=()):
        obtenu, sortie = resultat
        self.assertEqual(obtenu, code, 'code de retour %d au lieu de %d :\n%s' % (obtenu, code, sortie))
        for texte in contient:
            self.assertIn(texte, sortie)
        for texte in absent:
            self.assertNotIn(texte, sortie)

    def refuse(self, fichiers, contient, absent=()):
        self.attendu(self.controler(self.depot(fichiers)), 1, contient, absent)

    def accepte(self, fichiers, contient=()):
        self.attendu(self.controler(self.depot(fichiers)), 0, ['0 a corriger'] + list(contient))

    # --- Depot sain

    def test_un_depot_sain_passe_accents_compris_hors_des_scripts(self):
        self.accepte(
            {
                'controle/essai.sh': SHELL_SAIN,
                'outils/essai/essai.ps1': POWERSHELL_SAIN,
                'outils/essai/essai.cmd': '@echo off\r\necho bonjour\r\n',
                'docs/note.md': '# Élément\n\nUne note accentuée, avec une apostrophe : l’essai.\n',
                '.github/workflows/essai.yml': 'name: Contrôles\n',
            },
            ['1. Scripts en ASCII strict (4 script(s))', '2. Scripts shell : syntaxe et shellcheck (2 script(s))'],
        )

    def test_le_script_se_lance_aussi_depuis_un_sous_dossier(self):
        depot = self.depot({'controle/essai.sh': SHELL_SAIN})
        self.attendu(self.controler(depot, depuis='controle'), 0, ['0 a corriger', 'controle/essai.sh'])

    def test_un_fichier_suivi_puis_efface_ne_gene_pas(self):
        depot = self.depot({'controle/essai.sh': SHELL_SAIN, 'outils/ancien.ps1': POWERSHELL_SAIN})
        depot.commit('depart')
        depot.retirer('outils/ancien.ps1')
        self.attendu(self.controler(depot), 0, ['0 a corriger'], ['ancien.ps1'])

    def test_hors_d_un_depot_git_le_script_s_arrete_avec_le_code_2(self):
        depot = self.depot({}, avec_git=False)
        env = {'GIT_CEILING_DIRECTORIES': str(depot.dossier.parent)}
        self.attendu(self.controler(depot, env), 2, ['copie du depot Git'])

    # --- Scripts en ASCII strict

    def test_un_caractere_hors_ascii_dans_un_script_est_refuse(self):
        cas = [
            ('un accent dans un script PowerShell', 'outils/essai.ps1', 'Write-Host "terminé"\r\n'),
            ('une apostrophe typographique dans un script batch', 'outils/essai.cmd', 'echo l’essai\r\n'),
            ('un emoji dans un commentaire de script shell', 'controle/essai.sh', SHELL_SAIN + '# fini ✅\n'),
            ('une espace insecable dans un script batch', 'outils/essai.bat', 'echo bonjour\u00a0:\r\n'),
            ('un accent dans un module PowerShell', 'outils/essai.psm1', '# bibliothèque\r\n'),
            ("une marque d'ordre des octets", 'outils/essai.ps1', '\ufeff' + POWERSHELL_SAIN),
            ('un script enregistre en UTF-16', 'outils/essai.ps1', ('\ufeff' + POWERSHELL_SAIN).encode('utf-16-le')),
        ]
        for nom, chemin, contenu in cas:
            with self.subTest(nom):
                self.refuse({chemin: contenu}, ['A CORRIGER  %s : caractere hors ASCII' % chemin, '1 a corriger'])

    # --- Scripts shell

    def test_une_erreur_de_syntaxe(self):
        self.refuse(
            {'controle/essai.sh': '#!/usr/bin/env bash\nif true; then\n  echo "sans fin"\n'},
            ['A CORRIGER  controle/essai.sh : erreur de syntaxe'],
        )

    @unittest.skipUnless(SHELLCHECK, 'shellcheck manque sur cette machine')
    def test_une_remarque_de_shellcheck(self):
        self.refuse(
            {'controle/essai.sh': '#!/usr/bin/env bash\nrm -f $1\n'},
            ['A CORRIGER  controle/essai.sh : remarques de shellcheck', 'SC2086'],
        )

    def sans_shellcheck(self, depot):
        """Un dossier de commandes sans shellcheck, pour jouer la machine ou il manque."""
        commandes = depot.dossier / '.bin-essai'
        commandes.mkdir()
        for commande in ('bash', 'git', 'grep', 'sed', 'head', 'cut', 'sort', 'awk'):
            os.symlink(trouver(commande), commandes / commande)
        depot.poser({'.gitignore': '.bin-essai/\n'})
        return {'PATH': str(commandes)}

    def test_sans_shellcheck_seule_la_syntaxe_est_verifiee_et_le_rapport_le_dit(self):
        depot = self.depot({'controle/essai.sh': SHELL_SAIN})
        self.attendu(
            self.controler(depot, self.sans_shellcheck(depot)),
            0,
            ['shellcheck est absent : seule la syntaxe est verifiee', 'controle/essai.sh (syntaxe seulement)'],
        )

    def test_sans_shellcheck_le_controle_echoue_quand_il_est_exige(self):
        depot = self.depot({'controle/essai.sh': SHELL_SAIN})
        env = self.sans_shellcheck(depot)
        env['SHELLCHECK_OBLIGATOIRE'] = '1'
        self.attendu(self.controler(depot, env), 1, ['A CORRIGER  shellcheck est absent de cette machine'])

    # --- Formes connues de secrets

    def test_chaque_forme_de_secret_est_signalee_sans_que_sa_valeur_soit_recopiee(self):
        for nom, ligne in FORMES:
            with self.subTest(nom):
                self.refuse(
                    {'notes/essai.txt': 'Une premiere ligne.\n%s\nUne derniere ligne.\n' % ligne},
                    ['A CORRIGER  notes/essai.txt : forme de secret reconnue', 'ligne 2', 'a tenir pour compromis'],
                    [ligne, 'ligne 1', 'ligne 3'],
                )

    def test_ce_qui_ressemble_a_un_secret_sans_en_etre_un_passe(self):
        self.accepte({'notes/essai.txt': '\n'.join(INNOCENTS) + '\n'})

    def test_la_mention_faux_positif_leve_le_signalement(self):
        self.accepte({'notes/essai.txt': '%s # controle-depot: faux positif\n' % MOT_DE_PASSE})

    def test_un_fichier_que_git_ignore_n_est_pas_controle(self):
        self.accepte({'.gitignore': 'prive/\n', 'prive/essai.txt': JETON + '\n'})

    def test_un_fichier_binaire_n_est_pas_lu(self):
        # Limite connue : une image ou une archive n'est pas lue, pour ne pas signaler des octets pris au hasard.
        image = bytes([0x89, 0x50, 0x4E, 0x47, 0x00, 0x00, 0x0A]) + (JETON + '\n').encode('ascii')
        self.accepte({'images/essai.png': image})

    def test_un_nom_de_fichier_avec_des_espaces_et_des_accents_est_bien_lu(self):
        self.refuse(
            {'notes/mon fichier privé.txt': JETON + '\n'},
            ['A CORRIGER  notes/mon fichier privé.txt : forme de secret reconnue', 'ligne 1'],
        )

    # --- Fichiers interdits

    def test_les_fichiers_interdits_ne_se_deposent_pas(self):
        interdits = [
            '.env',
            'conf/.env.production',
            'cles/serveur.pem',
            'cles/serveur.key',
            'cles/acces.ppk',
            'cles/id_ed25519',
            'cles/id_rsa',
            'coffre.kdbx',
            'certificat.pfx',
            'certificat.p12',
        ]
        for chemin in interdits:
            with self.subTest(chemin):
                self.refuse(
                    {chemin: 'contenu sans importance\n'},
                    ['A CORRIGER  %s : ce type de fichier ne se depose pas' % chemin],
                )

    def test_un_modele_de_reglages_et_une_cle_publique_passent(self):
        self.accepte(
            {
                '.env.example': 'ADRESSE_DU_SITE=https://example.com\n',
                'cles/id_ed25519.pub': 'ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIexempleexempleexempleexempleexemple essai\n',
            }
        )

    # --- Commits ajoutes depuis une base

    def test_un_secret_depose_puis_retire_est_retrouve_dans_le_commit_qui_l_a_introduit(self):
        depot = self.depot({'controle/essai.sh': SHELL_SAIN})
        base = depot.commit('depart')
        depot.poser({'notes/essai.txt': JETON + '\n'})
        fautif = depot.commit('ajout')
        depot.poser({'notes/essai.txt': 'Plus rien ici.\n'})
        depot.commit('retrait')

        # Sans base, le controle ne voit que l'etat actuel des fichiers, qui est propre.
        self.attendu(self.controler(depot), 0, ['0 a corriger'], ['5. Commits'])
        self.attendu(
            self.controler(depot, {'CONTROLE_BASE': base}),
            1,
            [
                'OK          aucune forme de secret reconnue dans',
                'A CORRIGER  commit %s : forme de secret reconnue dans une ligne ajoutee' % fautif[:10],
                'notes/essai.txt',
                'a tenir pour compromis',
            ],
            [JETON],
        )

    def test_des_commits_propres_passent(self):
        depot = self.depot({'controle/essai.sh': SHELL_SAIN})
        base = depot.commit('depart')
        depot.poser({'notes/essai.txt': 'Une note.\n'})
        depot.commit('ajout')
        depot.poser({'notes/essai.txt': 'Une note corrigee.\n'})
        depot.commit('correction')
        self.attendu(
            self.controler(depot, {'CONTROLE_BASE': base}),
            0,
            ['aucune forme de secret reconnue dans 2 commit(s)', '0 a corriger'],
        )

    def test_un_secret_plus_ancien_que_la_base_n_est_pas_reproche_a_la_branche(self):
        depot = self.depot({'notes/essai.txt': JETON + '\n'})
        depot.commit('ancien ajout')
        depot.poser({'notes/essai.txt': 'Plus rien ici.\n'})
        base = depot.commit('ancien retrait')
        depot.poser({'notes/autre.txt': 'Une note.\n'})
        depot.commit('ajout')
        self.attendu(
            self.controler(depot, {'CONTROLE_BASE': base}), 0, ['aucune forme de secret reconnue dans 1 commit(s)']
        )

    def test_la_mention_faux_positif_vaut_aussi_pour_les_commits(self):
        depot = self.depot({'controle/essai.sh': SHELL_SAIN})
        base = depot.commit('depart')
        depot.poser({'notes/essai.txt': '%s # controle-depot: faux positif\n' % MOT_DE_PASSE})
        depot.commit('ajout')
        self.attendu(self.controler(depot, {'CONTROLE_BASE': base}), 0, ['dans 1 commit(s)'])

    def test_une_base_introuvable_fait_echouer_le_controle(self):
        depot = self.depot({'controle/essai.sh': SHELL_SAIN})
        depot.commit('depart')
        self.attendu(
            self.controler(depot, {'CONTROLE_BASE': 'origin/branche-absente'}),
            1,
            ['A CORRIGER  base introuvable : origin/branche-absente'],
        )


if __name__ == '__main__':
    unittest.main()
