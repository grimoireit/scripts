#!/usr/bin/env python3
# controle/outils.py - regles, archive et publication des outils du depot
#
# Ou le lancer : dans une copie du depot, pendant une session de travail ou sur une machine de
#                GitHub Actions, sous Linux ou sous Windows. Python 3.10 ou plus recent, rien a
#                installer. Il ne se lance pas sur un serveur en service.
# Ce qu'il fait : il lit les dossiers de outils/, un par outil, et verifie pour chacun
#   1. son dossier et son manifeste outil.json ;
#   2. ses fichiers : noms, types admis, texte lisible, scripts en ASCII strict ;
#   3. l'en-tete de chaque script : cinq rubriques et l'avertissement de responsabilite ;
#   4. l'absence de valeur reelle : adresse IP ou MAC, identifiant GUID, adresse e-mail ;
#   5. son archive, refaite a l'identique d'une machine a l'autre, et l'empreinte annoncee ;
#   6. sa version : une version publiee ne change plus.
# Ce qu'il modifie : rien, sauf "construire" et "preparer-publication", qui ecrivent dans le
#                dossier donne par --sortie, et "empreinte --ecrire", qui met a jour le champ
#                "empreinte" de outil.json.
# Limites : le point 4 reconnait des formes. Il ne voit ni un nom de client, ni un nom de machine,
#           ni un numero de serie : il ne dispense pas de relire.
#
# Usage :
#   python3 controle/outils.py controler
#   python3 controle/outils.py empreinte <outil> [--ecrire]
#   python3 controle/outils.py construire <outil> --sortie <dossier>
#   python3 controle/outils.py preparer-publication --sortie <dossier>
#
# Faux positif au point 4 : ajouter la mention "controle-depot: faux positif" sur la ligne. Elle
# dit que la valeur est publique ou inventee et qu'elle a ete verifiee.
#
# Code de retour : 0 si tout est bon, 1 s'il reste quelque chose a corriger, 2 si la commande est
# mal ecrite ou lancee hors d'une copie du depot Git.

import argparse
import datetime
import hashlib
import json
import re
import struct
import subprocess
import sys
import zlib
from pathlib import Path

VERSION = '1'
MENTION = 'controle-depot: faux positif'

DOSSIER_OUTILS = 'outils'
MANIFESTE = 'outil.json'
LISEZ_MOI = 'README.md'
LICENCE = 'LICENSE'

# Les scripts portent un en-tete et l'avertissement ; les autres fichiers accompagnent.
SCRIPTS = ('.ps1', '.psm1', '.cmd', '.bat', '.sh')
ACCOMPAGNEMENT = ('.psd1', '.md', '.txt', '.json', '.xml', '.csv', '.ini', '.conf', '.yml', '.yaml')
# Fins de ligne dans l'archive : celles du fichier .gitattributes.
FIN_DE_LIGNE_WINDOWS = ('.ps1', '.psm1', '.psd1', '.cmd', '.bat')
EXECUTABLES = ('.sh',)

TAILLE_MAX = 1024 * 1024
LONGUEUR_MAX_DU_CHEMIN = 120
LIGNES_D_EN_TETE = 80

RUBRIQUES = ("Ce qu'il fait", 'Ou le lancer', "Ce qu'il modifie", 'Teste sur', 'Version')

CHAMPS = ('resume', 'version', 'teste_sur', 'teste_le', 'journal', 'empreinte')
CHAMPS_DU_JOURNAL = ('version', 'date', 'note')

RE_NOM_D_OUTIL = re.compile(r'^[a-z0-9]+(?:-[a-z0-9]+)*$')
RE_NOM_DE_FICHIER = re.compile(r'^[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?$')
RE_VERSION = re.compile(r'^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$')
RE_EMPREINTE = re.compile(r'^[a-f0-9]{64}$')
NOMS_RESERVES = frozenset(
    ['con', 'prn', 'aux', 'nul'] + ['com%d' % n for n in range(1, 10)] + ['lpt%d' % n for n in range(1, 10)]
)

# --- Valeurs reelles : memes regles que les fiches du site pour les adresses IP.
RE_IPV4 = re.compile(r'(?<![\w.])(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(?!\w|\.\d)', re.ASCII)
# Un crochet fermant avant "::" est un appel de methode en PowerShell, pas une adresse.
RE_IPV6 = re.compile(r'(?<![\w:.%\]-])((?:[0-9A-Fa-f]{1,4})?(?::[0-9A-Fa-f]{0,4}){2,7})(?![\w:]|\.\d)', re.ASCII)
RE_MAC = re.compile(r'(?<![0-9A-Fa-f:-])((?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2})(?![0-9A-Fa-f:-])')
RE_GUID = re.compile(r'(?<![0-9A-Fa-f-])([0-9A-Fa-f]{8}-(?:[0-9A-Fa-f]{4}-){3}[0-9A-Fa-f]{12})(?![0-9A-Fa-f-])')
RE_COURRIEL = re.compile(r'(?<![\w.+-])[A-Za-z0-9._%+-]+@((?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,})(?![\w-])', re.ASCII)
RE_FAUX_EXEMPLE = re.compile(r'(?<![\w.-])(?:[a-z0-9-]+\.)*exemple\.fr(?![\w-])', re.ASCII | re.IGNORECASE)

RESEAU_INTERNE_D_EXEMPLE = (10, 71)
RESOLVEURS_PUBLICS = frozenset(['1.1.1.1', '1.0.0.1', '8.8.8.8', '8.8.4.4', '9.9.9.9'])
MAC_DE_DOCUMENTATION = '00005e0053'
DOMAINES_ADMIS = frozenset(['example.com', 'example.org', 'example.net', 'grimoire-it.fr'])
SUFFIXES_ADMIS = ('.example', '.test', '.invalid', '.localhost')

GENRES = {
    'ipv4': "adresse IPv4 qui n'est pas une adresse d'exemple",
    'ipv6': "adresse IPv6 qui n'est pas une adresse d'exemple",
    'mac': "adresse MAC hors de la plage de documentation 00:00:5E:00:53:xx",
    'guid': "identifiant GUID qui n'est pas un identifiant d'exemple",
    'courriel': "adresse e-mail hors des domaines d'exemple",
    'domaine': 'exemple.fr appartient a quelqu un : employer example.com',
}


class Arret(Exception):
    """La commande ne peut pas continuer : le message dit pourquoi."""


class Rapport:
    """Lignes du rapport, comptees comme dans controle-depot.sh."""

    def __init__(self, ecrire=print):
        self.bons = 0
        self.mauvais = 0
        self._ecrire = ecrire

    def ligne(self, texte=''):
        self._ecrire(texte)

    def ok(self, texte):
        self.bons += 1
        self._ecrire('OK          ' + texte)

    def ko(self, texte, details=()):
        self.mauvais += 1
        self._ecrire('A CORRIGER  ' + texte)
        for detail in list(details)[:10]:
            self._ecrire('              ' + detail[:160])

    def note(self, texte):
        self._ecrire('            ' + texte)


# ---------------------------------------------------------------------------
# Git : la racine du depot et les versions deja publiees
# ---------------------------------------------------------------------------


def git(racine, *arguments):
    """Lance git dans le depot ; renvoie (code de retour, sortie)."""
    try:
        resultat = subprocess.run(
            ['git', '-C', str(racine)] + list(arguments),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except OSError:
        return 127, ''
    return resultat.returncode, resultat.stdout.decode('utf-8', errors='replace')


def verifier_le_depot(racine):
    code, sortie = git(racine, 'rev-parse', '--is-shallow-repository')
    if code != 0:
        raise Arret('Ce script se lance dans une copie du depot Git.')
    if sortie.strip() == 'true':
        raise Arret(
            'Copie partielle du depot : les versions publiees ne sont pas toutes visibles. '
            'La completer avec : git fetch --unshallow --tags origin'
        )


def versions_publiees(racine, nom):
    """Les versions de l'outil qui ont une etiquette <nom>-v<version>, de la plus ancienne a la plus recente."""
    code, sortie = git(racine, 'tag', '--list', nom + '-v*')
    if code != 0:
        raise Arret('Les etiquettes du depot sont illisibles.')
    versions = []
    for etiquette in sortie.split():
        version = etiquette[len(nom) + 2 :]
        if RE_VERSION.match(version):
            versions.append(version)
    return sorted(versions, key=en_nombres)


def empreinte_publiee(racine, nom, version):
    """L'empreinte inscrite dans le manifeste au moment de la publication, ou None."""
    code, sortie = git(racine, 'show', '%s:%s/%s/%s' % (etiquette_de(nom, version), DOSSIER_OUTILS, nom, MANIFESTE))
    if code != 0:
        return None
    try:
        valeur = json.loads(sortie).get('empreinte')
    except (ValueError, AttributeError):
        return None
    return valeur if isinstance(valeur, str) else None


def en_nombres(version):
    return tuple(int(partie) for partie in version.split('.'))


def etiquette_de(nom, version):
    return '%s-v%s' % (nom, version)


def nom_de_l_archive(nom, version):
    return '%s-%s.zip' % (nom, version)


# ---------------------------------------------------------------------------
# Manifeste
# ---------------------------------------------------------------------------


def lire_date(valeur):
    """Une date AAAA-MM-JJ, ou None si la valeur n'en est pas une."""
    if not isinstance(valeur, str) or not re.match(r'^\d{4}-\d{2}-\d{2}$', valeur):
        return None
    try:
        return datetime.date.fromisoformat(valeur)
    except ValueError:
        return None


def _sans_doublon(paires):
    cles = [cle for cle, _ in paires]
    for cle in cles:
        if cles.count(cle) > 1:
            raise ValueError('champ en double : %s' % cle)
    return dict(paires)


def lire_manifeste(dossier):
    """Renvoie (manifeste ou None, liste des erreurs)."""
    chemin = dossier / MANIFESTE
    if not chemin.is_file():
        return None, ['%s manque' % MANIFESTE]
    try:
        texte = chemin.read_bytes().decode('utf-8')
    except UnicodeDecodeError:
        return None, ["%s n'est pas en UTF-8" % MANIFESTE]
    try:
        donnees = json.loads(texte, object_pairs_hook=_sans_doublon)
    except json.JSONDecodeError as erreur:
        return None, ['%s illisible, ligne %d' % (MANIFESTE, erreur.lineno)]
    except ValueError as erreur:
        return None, ['%s : %s' % (MANIFESTE, erreur)]
    if not isinstance(donnees, dict):
        return None, ['%s doit contenir un objet' % MANIFESTE]
    erreurs = verifier_manifeste(donnees)
    return donnees, erreurs


def verifier_manifeste(donnees):
    erreurs = []
    for champ in sorted(set(donnees) - set(CHAMPS)):
        erreurs.append('champ inconnu : %s' % ascii(champ))
    for champ in CHAMPS:
        if champ not in donnees:
            erreurs.append('champ manquant : %s' % champ)
    if erreurs:
        return erreurs

    resume = donnees['resume']
    if not isinstance(resume, str) or not 20 <= len(resume) <= 200 or '\n' in resume:
        erreurs.append('resume : une phrase de 20 a 200 caracteres, sur une ligne')

    version = donnees['version']
    if not isinstance(version, str) or not RE_VERSION.match(version):
        erreurs.append('version : trois nombres separes par des points, par exemple 1.0.0')

    teste_sur = donnees['teste_sur']
    if (
        not isinstance(teste_sur, list)
        or not teste_sur
        or any(not isinstance(valeur, str) or len(valeur.strip()) < 3 for valeur in teste_sur)
    ):
        erreurs.append("teste_sur : au moins un systeme sur lequel l'outil a ete essaye")

    if lire_date(donnees['teste_le']) is None:
        erreurs.append("teste_le : la date de l'essai, par exemple 2026-12-14")

    if not isinstance(donnees['empreinte'], str) or not RE_EMPREINTE.match(donnees['empreinte']):
        erreurs.append('empreinte : 64 caracteres hexadecimaux en minuscules')

    journal = donnees['journal']
    if not isinstance(journal, list) or not journal:
        erreurs.append('journal : au moins une entree, la plus recente en premier')
        return erreurs
    for rang, entree in enumerate(journal, start=1):
        if not isinstance(entree, dict) or sorted(entree) != sorted(CHAMPS_DU_JOURNAL):
            erreurs.append('journal, entree %d : trois champs, version, date et note' % rang)
            continue
        if not isinstance(entree['version'], str) or not RE_VERSION.match(entree['version']):
            erreurs.append('journal, entree %d : version mal ecrite' % rang)
        if lire_date(entree['date']) is None:
            erreurs.append('journal, entree %d : date mal ecrite' % rang)
        if not isinstance(entree['note'], str) or len(entree['note'].strip()) < 5 or '\n' in entree['note']:
            erreurs.append('journal, entree %d : note trop courte, ou sur plusieurs lignes' % rang)
    if erreurs:
        return erreurs

    if journal[0]['version'] != version:
        erreurs.append('journal : la premiere entree doit porter la version %s' % version)
    for rang in range(len(journal) - 1):
        if en_nombres(journal[rang]['version']) <= en_nombres(journal[rang + 1]['version']):
            erreurs.append('journal : les versions vont de la plus recente a la plus ancienne')
            break
    for rang in range(len(journal) - 1):
        if lire_date(journal[rang]['date']) < lire_date(journal[rang + 1]['date']):
            erreurs.append('journal : les dates vont de la plus recente a la plus ancienne')
            break
    return erreurs


# ---------------------------------------------------------------------------
# Fichiers de l'outil
# ---------------------------------------------------------------------------


def extension(chemin):
    """L'extension telle qu'elle est ecrite, ou '' : README.md donne .md, LICENSE donne ''."""
    nom = chemin.rsplit('/', 1)[-1]
    return nom[nom.rindex('.') :] if '.' in nom else ''


def inventaire(dossier):
    """Les fichiers qui partent dans l'archive, en chemins relatifs avec des barres obliques, et les erreurs."""
    fichiers = []
    erreurs = []
    for chemin in sorted(dossier.rglob('*'), key=lambda p: p.relative_to(dossier).as_posix()):
        relatif = chemin.relative_to(dossier).as_posix()
        if chemin.is_symlink():
            erreurs.append('%s : un lien ne se depose pas' % ascii(relatif))
            continue
        nom = chemin.name
        if not RE_NOM_DE_FICHIER.match(nom) or nom.split('.')[0].lower() in NOMS_RESERVES:
            erreurs.append(
                '%s : nom refuse (lettres sans accent, chiffres, point, tiret et tiret bas)' % ascii(relatif)
            )
            continue
        if chemin.is_dir():
            continue
        if not chemin.is_file():
            erreurs.append("%s : ce n'est pas un fichier ordinaire" % relatif)
            continue
        if relatif == MANIFESTE:
            continue
        if relatif == LICENCE:
            erreurs.append("%s : l'archive ajoute elle-meme la licence du depot" % relatif)
            continue
        if extension(relatif) not in SCRIPTS + ACCOMPAGNEMENT:
            erreurs.append('%s : type de fichier non admis dans un outil' % relatif)
            continue
        if len(relatif) > LONGUEUR_MAX_DU_CHEMIN:
            erreurs.append('%s : chemin de plus de %d caracteres' % (relatif, LONGUEUR_MAX_DU_CHEMIN))
            continue
        if chemin.stat().st_size > TAILLE_MAX:
            erreurs.append('%s : plus de %d octets' % (relatif, TAILLE_MAX))
            continue
        fichiers.append(relatif)
    # Sous Windows, deux noms qui ne different que par la casse designent le meme fichier.
    vus = {}
    for relatif in fichiers:
        cle = relatif.lower()
        if cle in vus:
            erreurs.append('%s et %s ne different que par la casse' % (vus[cle], relatif))
        vus[cle] = relatif
    return fichiers, erreurs


def lire_texte(chemin, relatif):
    """Renvoie (octets, texte, erreur) : le fichier doit etre du texte en UTF-8, sans marque d'ordre des octets."""
    octets = chemin.read_bytes()
    if b'\x00' in octets:
        return octets, None, "%s : fichier binaire, ou texte en UTF-16" % relatif
    if octets.startswith(b'\xef\xbb\xbf'):
        return octets, None, "%s : marque d'ordre des octets en tete du fichier" % relatif
    try:
        return octets, octets.decode('utf-8'), None
    except UnicodeDecodeError:
        return octets, None, "%s : texte qui n'est pas en UTF-8" % relatif


def lignes_hors_ascii(octets):
    """Numeros des lignes qui portent un octet hors de l'ASCII imprimable et des blancs."""
    numeros = []
    for numero, ligne in enumerate(octets.split(b'\n'), start=1):
        if any(not (32 <= octet <= 126 or octet in (9, 10, 11, 12, 13)) for octet in ligne):
            numeros.append(numero)
    return numeros


# ---------------------------------------------------------------------------
# En-tete des scripts
# ---------------------------------------------------------------------------

RE_MARQUE_DE_COMMENTAIRE = re.compile(r'^(?:#+|::|@?rem(?=\s|$))\s?', re.IGNORECASE)


def texte_de_commentaire(ligne):
    """La ligne sans sa marque de commentaire (#, ::, REM) ni ses blancs."""
    return RE_MARQUE_DE_COMMENTAIRE.sub('', ligne.strip(), count=1).strip()


def en_tete(texte):
    return [texte_de_commentaire(ligne) for ligne in texte.splitlines()[:LIGNES_D_EN_TETE]]


def verifier_en_tete(texte, version, avertissement):
    """Erreurs de l'en-tete d'un script : rubriques, version, avertissement de responsabilite."""
    erreurs = []
    lignes = en_tete(texte)
    valeurs = {}
    for rubrique in RUBRIQUES:
        motif = re.compile(r'^' + re.escape(rubrique) + r'\s*:\s*(\S.*)$', re.IGNORECASE)
        for ligne in lignes:
            trouve = motif.match(ligne)
            if trouve:
                valeurs[rubrique] = trouve.group(1).strip()
                break
    manquantes = [rubrique for rubrique in RUBRIQUES if rubrique not in valeurs]
    if manquantes:
        erreurs.append('rubrique(s) absente(s) de l en-tete : %s' % ', '.join(manquantes))
    if 'Version' in valeurs and valeurs['Version'] != version:
        erreurs.append('l en-tete annonce la version %s, le manifeste la version %s' % (valeurs['Version'], version))
    present = any(
        lignes[debut : debut + len(avertissement)] == avertissement
        for debut in range(max(0, len(lignes) - len(avertissement) + 1))
    )
    if not present:
        erreurs.append(
            'avertissement de responsabilite absent ou modifie : le recopier de controle/textes/avertissement.txt'
        )
    return erreurs


# ---------------------------------------------------------------------------
# Valeurs reelles
# ---------------------------------------------------------------------------


def _ipv4_admise(octets):
    a, b, c = octets[0], octets[1], octets[2]
    if (a, b) == RESEAU_INTERNE_D_EXEMPLE:
        return True
    if a in (0, 127, 255):
        return True
    if 224 <= a <= 239:
        return True
    if (a, b) == (169, 254):
        return True
    return (a, b, c) in ((192, 0, 2), (198, 51, 100), (203, 0, 113))


def _lire_ipv6(texte):
    moities = texte.split('::')
    if len(moities) > 2:
        return None

    def groupes(partie):
        if partie == '':
            return []
        valeurs = []
        for morceau in partie.split(':'):
            if not re.match(r'^[0-9A-Fa-f]{1,4}$', morceau):
                return None
            valeurs.append(int(morceau, 16))
        return valeurs

    debut = groupes(moities[0])
    if debut is None:
        return None
    if len(moities) == 1:
        return debut if len(debut) == 8 else None
    fin = groupes(moities[1])
    if fin is None or len(debut) + len(fin) > 7:
        return None
    return debut + [0] * (8 - len(debut) - len(fin)) + fin


def _ipv6_admise(groupes):
    premier = groupes[0]
    if all(valeur == 0 for valeur in groupes):
        return True
    if all(valeur == 0 for valeur in groupes[:7]) and groupes[7] == 1:
        return True
    if premier & 0xFFC0 == 0xFE80:
        return True
    if premier & 0xFF00 == 0xFF00:
        return True
    return premier == 0x2001 and groupes[1] == 0x0DB8


def valeurs_reelles(texte):
    """Liste de (numero de ligne, genre) : ce qui ressemble a une valeur reelle. La valeur n'est pas renvoyee."""
    trouvees = []
    for numero, ligne in enumerate(texte.splitlines(), start=1):
        if MENTION in ligne:
            continue
        genres = set()
        for trouve in RE_IPV4.finditer(ligne):
            nombres = trouve.groups()
            # Un zero en tete ou un nombre au-dela de 255 : un numero de version, pas une adresse.
            if any(len(nombre) > 1 and nombre.startswith('0') for nombre in nombres):
                continue
            octets = [int(nombre) for nombre in nombres]
            if any(octet > 255 for octet in octets):
                continue
            if trouve.group(0) in RESOLVEURS_PUBLICS or _ipv4_admise(octets):
                continue
            genres.add('ipv4')
        for trouve in RE_IPV6.finditer(ligne):
            groupes = _lire_ipv6(trouve.group(1))
            if groupes is not None and not _ipv6_admise(groupes):
                genres.add('ipv6')
        for trouve in RE_MAC.finditer(ligne):
            chiffres = re.sub(r'[:-]', '', trouve.group(1)).lower()
            if not (chiffres.startswith(MAC_DE_DOCUMENTATION) or chiffres in ('0' * 12, 'f' * 12)):
                genres.add('mac')
        for trouve in RE_GUID.finditer(ligne):
            if len(set(trouve.group(1).replace('-', '').lower())) > 1:
                genres.add('guid')
        for trouve in RE_COURRIEL.finditer(ligne):
            domaine = trouve.group(1).lower()
            if domaine not in DOMAINES_ADMIS and not domaine.endswith(SUFFIXES_ADMIS):
                genres.add('courriel')
        if RE_FAUX_EXEMPLE.search(ligne):
            genres.add('domaine')
        for genre in sorted(genres):
            trouvees.append((numero, genre))
    return trouvees


# ---------------------------------------------------------------------------
# Archive
# ---------------------------------------------------------------------------


def normaliser(octets, ext):
    """Fins de ligne de l'archive : CRLF pour les scripts Windows, LF pour le reste."""
    texte = octets.replace(b'\r\n', b'\n').replace(b'\r', b'\n')
    if ext in FIN_DE_LIGNE_WINDOWS:
        texte = texte.replace(b'\n', b'\r\n')
    return texte


def ecrire_zip(entrees, jour):
    """Une archive zip sans compression, ecrite octet par octet.

    Rien n'y depend de la machine, de l'heure ni de la version de Python : les memes fichiers donnent
    les memes octets, donc la meme empreinte. entrees : liste de (nom, octets, droits Unix).
    """
    heure_dos = 0
    date_dos = ((jour.year - 1980) << 9) | (jour.month << 5) | jour.day
    morceaux = []
    repertoire = []
    position = 0
    for nom, octets, droits in entrees:
        nom_code = nom.encode('ascii')
        controle = zlib.crc32(octets) & 0xFFFFFFFF
        taille = len(octets)
        locale = struct.pack(
            '<IHHHHHIIIHH', 0x04034B50, 10, 0, 0, heure_dos, date_dos, controle, taille, taille, len(nom_code), 0
        )
        repertoire.append(
            struct.pack(
                '<IHHHHHHIIIHHHHHII',
                0x02014B50,
                (3 << 8) | 20,
                10,
                0,
                0,
                heure_dos,
                date_dos,
                controle,
                taille,
                taille,
                len(nom_code),
                0,
                0,
                0,
                0,
                (droits << 16) & 0xFFFFFFFF,
                position,
            )
            + nom_code
        )
        morceaux.append(locale + nom_code + octets)
        position += len(locale) + len(nom_code) + taille
    central = b''.join(repertoire)
    fin = struct.pack('<IHHHHIIH', 0x06054B50, 0, 0, len(entrees), len(entrees), len(central), position, 0)
    return b''.join(morceaux) + central + fin


def composer_l_archive(racine, nom, manifeste, fichiers):
    """Les octets de l'archive <nom>-<version>.zip : les fichiers de l'outil et la licence du depot."""
    dossier = racine / DOSSIER_OUTILS / nom
    prefixe = '%s-%s/' % (nom, manifeste['version'])
    entrees = []
    for relatif in fichiers:
        ext = extension(relatif)
        droits = 0o100755 if ext in EXECUTABLES else 0o100644
        entrees.append((prefixe + relatif, normaliser((dossier / relatif).read_bytes(), ext), droits))
    entrees.append((prefixe + LICENCE, normaliser((racine / LICENCE).read_bytes(), ''), 0o100644))
    entrees.sort(key=lambda entree: entree[0])
    return ecrire_zip(entrees, lire_date(manifeste['journal'][0]['date']))


def empreinte_de(octets):
    return hashlib.sha256(octets).hexdigest()


# ---------------------------------------------------------------------------
# Controle d'un outil
# ---------------------------------------------------------------------------


class Outil:
    """Ce que le controle a etabli sur un outil."""

    def __init__(self, nom):
        self.nom = nom
        self.manifeste = None
        self.fichiers = []
        self.archive = None  # octets de l'archive, si elle a pu etre composee
        self.empreinte = None
        self.nouvelle = False  # sa version n'a pas encore d'etiquette


def lire_avertissement(racine):
    chemin = racine / 'controle' / 'textes' / 'avertissement.txt'
    return [ligne.strip() for ligne in chemin.read_text(encoding='ascii').splitlines() if ligne.strip()]


def lire_avertissement_du_site(racine):
    return (racine / 'controle' / 'textes' / 'avertissement.md').read_text(encoding='utf-8').strip()


def lister_les_outils(racine):
    """Renvoie (noms des dossiers d'outils, entrees de outils/ qui n'ont rien a y faire)."""
    base = racine / DOSSIER_OUTILS
    noms = []
    intrus = []
    if not base.is_dir():
        return noms, intrus
    for entree in sorted(base.iterdir(), key=lambda p: p.name):
        if entree.is_dir() and not entree.is_symlink():
            noms.append(entree.name)
        elif entree.name != LISEZ_MOI:
            intrus.append(entree.name)
    return noms, intrus


def controler_un_outil(racine, nom, rapport, avertissement):
    outil = Outil(nom)
    dossier = racine / DOSSIER_OUTILS / nom
    rapport.ligne('Outil %s' % ascii(nom).strip("'"))

    # 1. Dossier et manifeste
    if not RE_NOM_D_OUTIL.match(nom):
        rapport.ko('nom du dossier : minuscules, chiffres et tirets, comme une adresse du site')
        return outil
    manifeste, erreurs = lire_manifeste(dossier)
    if erreurs:
        rapport.ko('manifeste %s' % MANIFESTE, erreurs)
    if manifeste is None or erreurs:
        return outil
    outil.manifeste = manifeste
    version = manifeste['version']
    rapport.ok('manifeste : version %s, essai du %s' % (version, manifeste['teste_le']))

    # 2. Fichiers
    fichiers, erreurs = inventaire(dossier)
    textes = {}
    for relatif in fichiers:
        octets, texte, erreur = lire_texte(dossier / relatif, relatif)
        if erreur:
            erreurs.append(erreur)
            continue
        if extension(relatif) in SCRIPTS:
            numeros = lignes_hors_ascii(octets)
            if numeros:
                erreurs.append(
                    '%s : caractere hors ASCII, ligne(s) %s' % (relatif, ', '.join(str(n) for n in numeros[:5]))
                )
                continue
        textes[relatif] = texte
    scripts = [relatif for relatif in fichiers if extension(relatif) in SCRIPTS]
    if not scripts:
        erreurs.append('aucun script (%s)' % ', '.join(SCRIPTS))
    if LISEZ_MOI not in fichiers:
        erreurs.append("%s manque : il dit ce que fait l'outil, ou il se lance et ce qu'il modifie" % LISEZ_MOI)
    if erreurs:
        rapport.ko('fichiers', erreurs)
        return outil
    outil.fichiers = fichiers
    rapport.ok('%d fichier(s), dont %d script(s)' % (len(fichiers), len(scripts)))

    # 3. En-tete des scripts
    for relatif in scripts:
        erreurs = verifier_en_tete(textes[relatif], version, avertissement)
        if erreurs:
            rapport.ko('en-tete de %s' % relatif, erreurs)
        else:
            rapport.ok('en-tete de %s : rubriques, version et avertissement' % relatif)

    # 4. Valeurs reelles, dans les fichiers et dans le manifeste
    a_lire = dict(textes)
    a_lire[MANIFESTE] = (dossier / MANIFESTE).read_bytes().decode('utf-8')
    signalements = []
    for relatif in sorted(a_lire):
        for numero, genre in valeurs_reelles(a_lire[relatif]):
            signalements.append('%s, ligne %d : %s' % (relatif, numero, GENRES[genre]))
    if signalements:
        rapport.ko('valeurs reelles', signalements)
    else:
        rapport.ok('aucune adresse, aucun identifiant ni aucune adresse e-mail hors des valeurs d exemple')

    # 5. Archive et empreinte
    outil.archive = composer_l_archive(racine, nom, manifeste, fichiers)
    outil.empreinte = empreinte_de(outil.archive)
    archive = nom_de_l_archive(nom, version)
    if outil.empreinte != manifeste['empreinte']:
        rapport.ko(
            "empreinte : le manifeste n'annonce pas celle de l'archive",
            [
                'archive %s : %s' % (archive, outil.empreinte),
                'pour l inscrire : python3 controle/outils.py empreinte %s --ecrire' % nom,
            ],
        )
    else:
        rapport.ok('archive %s : %d octets, empreinte %s' % (archive, len(outil.archive), outil.empreinte))

    # 6. Version : une version publiee ne change plus
    publiees = versions_publiees(racine, nom)
    dans_le_journal = [entree['version'] for entree in manifeste['journal']]
    oubliees = [publiee for publiee in publiees if publiee not in dans_le_journal]
    if oubliees:
        rapport.ko('journal : version(s) publiee(s) absente(s) : %s' % ', '.join(oubliees))
    if version in publiees:
        publiee = empreinte_publiee(racine, nom, version)
        if publiee != outil.empreinte:
            rapport.ko(
                'version %s deja publiee : son archive ne se modifie plus' % version,
                ['toute modification des fichiers demande une nouvelle version, inscrite en tete du journal'],
            )
        else:
            rapport.ok('version %s : deja publiee, archive inchangee' % version)
    elif publiees and en_nombres(version) < en_nombres(publiees[-1]):
        rapport.ko('version %s : inferieure a la derniere version publiee, %s' % (version, publiees[-1]))
    else:
        outil.nouvelle = True
        rapport.ok('version %s : nouvelle, publiee des la fusion dans main' % version)
    return outil


def controler(racine, rapport):
    """Controle tous les outils ; renvoie la liste des objets Outil."""
    rapport.ligne('Controle des outils, version %s' % VERSION)
    rapport.ligne('Dossier : %s' % racine)
    rapport.ligne()

    avertissement = lire_avertissement(racine)
    attendu = lire_avertissement_du_site(racine)
    lisez_moi = racine / LISEZ_MOI
    present = lisez_moi.is_file() and attendu in lisez_moi.read_text(encoding='utf-8')
    if present:
        rapport.ok("%s : avertissement de responsabilite present" % LISEZ_MOI)
    else:
        rapport.ko(
            "%s : avertissement de responsabilite absent ou modifie" % LISEZ_MOI,
            ['le recopier de controle/textes/avertissement.md'],
        )

    noms, intrus = lister_les_outils(racine)
    if intrus:
        rapport.ko(
            '%s/ ne contient que des dossiers d outils et son %s' % (DOSSIER_OUTILS, LISEZ_MOI),
            [ascii(nom) for nom in intrus],
        )
    rapport.ligne()

    outils = []
    for nom in noms:
        outils.append(controler_un_outil(racine, nom, rapport, avertissement))
        rapport.ligne()
    if not noms:
        rapport.ligne("Aucun outil dans %s/ pour l'instant." % DOSSIER_OUTILS)
        rapport.ligne()
    rapport.ligne('Bilan : %d bon(s), %d a corriger' % (rapport.bons, rapport.mauvais))
    return outils


# ---------------------------------------------------------------------------
# Commandes
# ---------------------------------------------------------------------------


def notes_de_publication(racine, outil):
    """Le texte qui accompagne une version publiee."""
    manifeste = outil.manifeste
    entree = manifeste['journal'][0]
    modele = (racine / 'controle' / 'textes' / 'publication.md').read_text(encoding='utf-8')
    valeurs = {
        'resume': manifeste['resume'],
        'version': manifeste['version'],
        'date': entree['date'],
        'note': entree['note'],
        'teste_sur': ' ; '.join(manifeste['teste_sur']),
        'teste_le': manifeste['teste_le'],
        'archive': nom_de_l_archive(outil.nom, manifeste['version']),
        'taille': str(len(outil.archive)),
        'empreinte': outil.empreinte,
        'avertissement': lire_avertissement_du_site(racine),
    }
    # En une seule passe : une accolade venue d'un texte du manifeste n'est pas relue comme un champ.
    return re.sub(r'\{([a-z_]+)\}', lambda champ: valeurs.get(champ.group(1), champ.group(0)), modele)


def ecrire_l_archive(outil, sortie):
    """Ecrit l'archive et le fichier de son empreinte, au format de sha256sum."""
    sortie.mkdir(parents=True, exist_ok=True)
    archive = nom_de_l_archive(outil.nom, outil.manifeste['version'])
    (sortie / archive).write_bytes(outil.archive)
    ligne = '%s  %s\n' % (outil.empreinte, archive)
    (sortie / (archive + '.sha256')).write_bytes(ligne.encode('ascii'))
    return archive


def _silencieux(_texte=''):
    return None


def _outil_bon(racine, nom):
    """Controle un outil sans rien afficher."""
    noms, _ = lister_les_outils(racine)
    if nom not in noms:
        raise Arret('Aucun dossier %s/%s.' % (DOSSIER_OUTILS, nom))
    return controler_un_outil(racine, nom, Rapport(_silencieux), lire_avertissement(racine))


def commande_controler(racine, _arguments):
    rapport = Rapport()
    controler(racine, rapport)
    return 1 if rapport.mauvais else 0


def commande_empreinte(racine, arguments):
    outil = _outil_bon(racine, arguments.outil)
    if outil.empreinte is None:
        raise Arret("L'archive ne peut pas etre composee : lancer d'abord la commande controler.")
    print(outil.empreinte)
    if arguments.ecrire and outil.empreinte != outil.manifeste['empreinte']:
        chemin = racine / DOSSIER_OUTILS / outil.nom / MANIFESTE
        texte = chemin.read_bytes().decode('utf-8')
        nouveau, nombre = re.subn(r'("empreinte"\s*:\s*")[^"]*(")', r'\g<1>' + outil.empreinte + r'\g<2>', texte)
        if nombre != 1:
            raise Arret('Champ "empreinte" introuvable dans %s.' % MANIFESTE)
        chemin.write_bytes(nouveau.encode('utf-8'))
        print('Empreinte inscrite dans %s/%s/%s.' % (DOSSIER_OUTILS, outil.nom, MANIFESTE))
    return 0


def commande_construire(racine, arguments):
    rapport = Rapport()
    noms, _ = lister_les_outils(racine)
    if arguments.outil not in noms:
        raise Arret('Aucun dossier %s/%s.' % (DOSSIER_OUTILS, arguments.outil))
    outil = controler_un_outil(racine, arguments.outil, rapport, lire_avertissement(racine))
    if rapport.mauvais or outil.archive is None:
        print()
        print("Archive non ecrite : il reste %d point(s) a corriger." % rapport.mauvais)
        return 1
    archive = ecrire_l_archive(outil, Path(arguments.sortie))
    print()
    print('Archive ecrite : %s' % (Path(arguments.sortie) / archive))
    return 0


def commande_preparer_publication(racine, arguments):
    rapport = Rapport()
    outils = controler(racine, rapport)
    sortie = Path(arguments.sortie)
    sortie.mkdir(parents=True, exist_ok=True)
    liste = sortie / 'a-publier.txt'
    liste.write_bytes(b'')
    print()
    if rapport.mauvais:
        print('Rien ne sera publie : il reste %d point(s) a corriger.' % rapport.mauvais)
        return 1
    etiquettes = []
    for outil in outils:
        if not outil.nouvelle:
            continue
        etiquette = etiquette_de(outil.nom, outil.manifeste['version'])
        dossier = sortie / etiquette
        ecrire_l_archive(outil, dossier)
        (dossier / 'notes.md').write_bytes(notes_de_publication(racine, outil).encode('utf-8'))
        titre = '%s %s\n' % (outil.nom, outil.manifeste['version'])
        (dossier / 'titre.txt').write_bytes(titre.encode('ascii'))
        etiquettes.append(etiquette)
    liste.write_bytes(''.join(etiquette + '\n' for etiquette in etiquettes).encode('ascii'))
    if etiquettes:
        print('A publier : %s' % ', '.join(etiquettes))
    else:
        print('Rien a publier : chaque version a deja son etiquette.')
    return 0


def main(arguments=None):
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(errors='backslashreplace')
    analyseur = argparse.ArgumentParser(description='Regles, archive et publication des outils du depot.')
    analyseur.add_argument(
        '--racine',
        default=str(Path(__file__).resolve().parent.parent),
        help='racine de la copie du depot (par defaut : celle ou se trouve ce script)',
    )
    commandes = analyseur.add_subparsers(dest='commande', required=True)
    commandes.add_parser('controler', help='controle tous les outils')
    empreinte = commandes.add_parser('empreinte', help="affiche l'empreinte de l'archive d'un outil")
    empreinte.add_argument('outil')
    empreinte.add_argument('--ecrire', action='store_true', help="l'inscrit dans outil.json")
    construire = commandes.add_parser('construire', help="ecrit l'archive d'un outil")
    construire.add_argument('outil')
    construire.add_argument('--sortie', required=True)
    preparer = commandes.add_parser('preparer-publication', help='ecrit ce que la publication envoie')
    preparer.add_argument('--sortie', required=True)
    choix = analyseur.parse_args(arguments)

    racine = Path(choix.racine).resolve()
    actions = {
        'controler': commande_controler,
        'empreinte': commande_empreinte,
        'construire': commande_construire,
        'preparer-publication': commande_preparer_publication,
    }
    try:
        verifier_le_depot(racine)
        return actions[choix.commande](racine, choix)
    except Arret as arret:
        print(str(arret), file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
