# Outils communs aux bancs d'essai : un depot Git jetable par cas.
#
# Chaque cas fabrique un petit depot dans un dossier temporaire, y pose des fichiers, lance le
# controle, puis compare le resultat a ce qui est attendu. Git n'y lit ni les reglages de la
# machine ni ceux du compte.

import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RACINE / 'controle'))

_REGLAGES = tempfile.NamedTemporaryFile(prefix='grimoire-git-', suffix='.conf', delete=False)
_REGLAGES.close()

ENVIRONNEMENT = dict(os.environ)
ENVIRONNEMENT.update(
    {
        'LANG': 'C.UTF-8',
        'GIT_CONFIG_GLOBAL': _REGLAGES.name,
        'GIT_CONFIG_NOSYSTEM': '1',
        'GIT_AUTHOR_NAME': 'Banc',
        'GIT_AUTHOR_EMAIL': 'banc@example.invalid',
        'GIT_COMMITTER_NAME': 'Banc',
        'GIT_COMMITTER_EMAIL': 'banc@example.invalid',
        'GIT_AUTHOR_DATE': '2026-12-01T12:00:00+00:00',
        'GIT_COMMITTER_DATE': '2026-12-01T12:00:00+00:00',
    }
)
for _cle in ('CONTROLE_BASE', 'SHELLCHECK_OBLIGATOIRE', 'GIT_DIR', 'GIT_WORK_TREE'):
    ENVIRONNEMENT.pop(_cle, None)
# Le controle des outils lance git lui-meme : il doit trouver le meme environnement.
os.environ.update({cle: ENVIRONNEMENT[cle] for cle in ENVIRONNEMENT if cle.startswith('GIT_')})


def effacer(chemin):
    """Efface un dossier et tout ce qu'il contient. Sous Windows, Git y pose des fichiers en lecture seule."""

    def forcer(fonction, cible, _erreur):
        try:
            os.chmod(cible, stat.S_IWRITE)
            fonction(cible)
        except OSError:
            pass

    if sys.version_info >= (3, 12):
        shutil.rmtree(chemin, onexc=forcer)
    else:
        shutil.rmtree(chemin, onerror=forcer)


def trouver(commande):
    """Le chemin d'une commande sur cette machine, ou None."""
    return shutil.which(commande)


def executer(arguments, dossier, env=None):
    """Lance une commande ; renvoie (code de retour, sortie et erreurs melees)."""
    environnement = dict(ENVIRONNEMENT)
    if env:
        environnement.update(env)
    resultat = subprocess.run(
        [str(argument) for argument in arguments],
        cwd=str(dossier),
        env=environnement,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    return resultat.returncode, resultat.stdout.decode('utf-8', errors='replace')


class Depot:
    """Un depot Git dans un dossier temporaire, efface a la sortie du bloc with."""

    def __init__(self, avec_git=True):
        self._avec_git = avec_git
        self.dossier = None

    def __enter__(self):
        self.dossier = Path(tempfile.mkdtemp(prefix='grimoire-banc-')).resolve()
        if self._avec_git:
            self.git('init', '-q', '-b', 'main')
        return self

    def __exit__(self, *_):
        if self.dossier.exists():
            effacer(self.dossier)
        return False

    def git(self, *arguments):
        code, sortie = executer(['git'] + list(arguments), self.dossier)
        if code != 0:
            raise AssertionError('git %s a echoue :\n%s' % (' '.join(arguments), sortie))
        return sortie.strip()

    def poser(self, fichiers):
        """fichiers : {chemin relatif: texte ou octets}. Le texte est ecrit en UTF-8, tel quel."""
        for chemin, contenu in fichiers.items():
            cible = self.dossier / chemin
            cible.parent.mkdir(parents=True, exist_ok=True)
            cible.write_bytes(contenu if isinstance(contenu, bytes) else contenu.encode('utf-8'))

    def retirer(self, chemin):
        (self.dossier / chemin).unlink()

    def commit(self, message):
        self.git('add', '-A')
        self.git('commit', '-q', '-m', message)
        return self.git('rev-parse', 'HEAD')

    def etiqueter(self, nom):
        self.git('tag', nom)
