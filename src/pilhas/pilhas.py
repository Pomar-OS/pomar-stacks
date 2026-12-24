#!/usr/bin/env python3
"""Pilhas na Mesa, como no macOS (clique direito na Mesa ▸ Usar Pilhas; ⌃⌘0). Projeto Pomar OS.

A Mesa do Plasma (cópia ajustada por macbook-menus-plasma com o MacPilhas.qml) chama este programa para saber
como agrupar os arquivos. Ele não usa o Qt (abre rápido) e responde em JSON, uma linha:
  macbook-pilhas --json [--pasta URL] [--agrupar MODO]
  macbook-pilhas --esperar HASH [--pasta URL] [--agrupar MODO]
      responde quando as pilhas mudarem (inotify na pasta da Mesa, sem consultar de tempos em tempos)
  macbook-pilhas --alternar | --usar sim|nao | --agrupar-mesa MODO      (⌃⌘0 e o menu: grava na Mesa do Plasma)
  macbook-pilhas --estado
MODO: tipo | abertura | adicao | modificacao | criacao | etiquetas.
Pastas, atalhos .desktop e arquivos ocultos ficam fora das pilhas, como no Finder. Uma pilha precisa de pelo
menos dois itens; o arquivo sozinho fica solto na Mesa.
Variáveis para os testes: MACBOOK_MESA (pasta), MACBOOK_PLASMA_LOG (grava o script do Plasma num arquivo),
POMAR_PILHAS_AGORA (relógio fixo, em segundos).
"""
import ctypes
import ctypes.util
import hashlib
import json
import mimetypes
import os
import re
import select
import struct
import subprocess
import sys
import time
from datetime import date, datetime, timedelta
from urllib.parse import quote, unquote

VERSAO = '1.0'
MINIMO = 2           # itens para formar uma pilha
TOPO = 12            # miniaturas por pilha (as 3 primeiras formam o leque; o resto, para folhear)

MODOS = [('tipo', 'Tipo'), ('abertura', 'Data da Última Abertura'), ('adicao', 'Data de Adição'),
         ('modificacao', 'Data de Modificação'), ('criacao', 'Data de Criação'), ('etiquetas', 'Etiquetas')]
NOMES_MODOS = dict(MODOS)

# Tipos, na ordem em que as pilhas aparecem (como no Finder, "Outros" por último)
TIPOS = [('capturas', 'Capturas de Tela'), ('documentos', 'Documentos'), ('apresentacoes', 'Apresentações'),
         ('filmes', 'Filmes'), ('imagens', 'Imagens'), ('musicas', 'Músicas'), ('pdfs', 'PDFs'),
         ('planilhas', 'Planilhas'), ('outros', 'Outros')]
NOMES_TIPOS = dict(TIPOS)
ORDEM_TIPOS = {k: i for i, (k, _) in enumerate(TIPOS)}

MESES = ['Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho', 'Julho', 'Agosto', 'Setembro', 'Outubro',
         'Novembro', 'Dezembro']

# Capturas: as do macbook-captura ("Captura de Tela 2026-12-24 às 10.00.00.png", "Gravação de Tela …") e as de
# outros programas (Spectacle, GNOME, macOS em inglês)
CAPTURA = re.compile(r'^(captura de tela|captura da tela|gravação de tela|gravação da tela|screenshot|screen shot|'
                     r'screen recording|captura)[ _-]', re.I)

EXT = {
    'planilhas': {'xls', 'xlsx', 'xlsm', 'ods', 'csv', 'tsv', 'numbers', 'fods'},
    'apresentacoes': {'ppt', 'pptx', 'pps', 'ppsx', 'odp', 'key', 'fodp'},
    'documentos': {'doc', 'docx', 'odt', 'rtf', 'txt', 'md', 'pages', 'fodt', 'tex', 'epub', 'html', 'htm',
                   'xml', 'json', 'log', 'ini', 'conf'},
    'pdfs': {'pdf'},
    'imagens': {'png', 'jpg', 'jpeg', 'gif', 'webp', 'bmp', 'tif', 'tiff', 'heic', 'heif', 'svg', 'avif', 'ico',
                'xcf', 'psd', 'raw', 'cr2', 'nef', 'dng'},
    'filmes': {'mp4', 'mkv', 'mov', 'avi', 'webm', 'm4v', 'mpg', 'mpeg', 'wmv', 'flv', '3gp', 'ogv'},
    'musicas': {'mp3', 'm4a', 'flac', 'ogg', 'oga', 'opus', 'wav', 'aac', 'wma', 'aiff', 'alac'},
}
POR_EXT = {e: k for k, v in EXT.items() for e in v}


# ---------------------------------------------------------------- ambiente

def agora():
    v = os.environ.get('POMAR_PILHAS_AGORA')
    return float(v) if v else time.time()


def pasta_mesa():
    """A pasta da Mesa: $MACBOOK_MESA, ou XDG_DESKTOP_DIR do user-dirs.dirs, ou ~/Desktop."""
    if os.environ.get('MACBOOK_MESA'):
        return os.environ['MACBOOK_MESA']
    casa = os.path.expanduser('~')
    cfg = os.environ.get('XDG_CONFIG_HOME') or os.path.join(casa, '.config')
    try:
        with open(os.path.join(cfg, 'user-dirs.dirs'), encoding='utf-8') as f:
            for linha in f:
                m = re.match(r'\s*XDG_DESKTOP_DIR\s*=\s*"(.*)"', linha)
                if m:
                    return m.group(1).replace('$HOME', casa)
    except OSError:
        pass
    return os.path.join(casa, 'Desktop')


def caminho_de_url(u):
    """desktop:/ ou file:///… → caminho local (ou '' se não for local)."""
    if not u:
        return ''
    if u.startswith('desktop:'):
        resto = unquote(u[len('desktop:'):]).lstrip('/')
        return os.path.join(pasta_mesa(), resto) if resto else pasta_mesa()
    if u.startswith('file://'):
        return unquote(u[len('file://'):])
    return u if u.startswith('/') else ''


def url_de(c):
    return 'file://' + quote(c)


# ---------------------------------------------------------------- tipo de cada arquivo

def mime_de(c):
    m, _ = mimetypes.guess_type(c, strict=False)
    if not m:
        ext = os.path.splitext(c)[1].lower().lstrip('.')
        m = {'heic': 'image/heic', 'md': 'text/markdown', 'numbers': 'application/x-iwork-numbers-sffnumbers',
             'pages': 'application/x-iwork-pages-sffpages', 'key': 'application/x-iwork-keynote-sffkey',
             'mkv': 'video/x-matroska', 'opus': 'audio/ogg', 'flac': 'audio/flac'}.get(ext, '')
    return m or 'application/octet-stream'


def tipo_de(nome, mime=None):
    """Chave do tipo (capturas, imagens, …) pelo nome e pelo tipo MIME."""
    mime = mime or mime_de(nome)
    base = os.path.basename(nome)
    if CAPTURA.match(base) and (mime.startswith('image/') or mime.startswith('video/')):
        return 'capturas'
    ext = os.path.splitext(base)[1].lower().lstrip('.')
    if ext in POR_EXT:
        return POR_EXT[ext]
    if mime == 'application/pdf':
        return 'pdfs'
    if mime.startswith('image/'):
        return 'imagens'
    if mime.startswith('video/'):
        return 'filmes'
    if mime.startswith('audio/'):
        return 'musicas'
    if 'spreadsheet' in mime or 'excel' in mime or mime in ('text/csv', 'text/tab-separated-values'):
        return 'planilhas'
    if 'presentation' in mime or 'powerpoint' in mime:
        return 'apresentacoes'
    if mime.startswith('text/') or 'wordprocessing' in mime or 'msword' in mime or 'opendocument.text' in mime \
            or mime in ('application/rtf', 'application/epub+zip'):
        return 'documentos'
    return 'outros'


GENERICOS = {'imagens': 'image-x-generic', 'capturas': 'image-x-generic', 'filmes': 'video-x-generic',
             'musicas': 'audio-x-generic', 'pdfs': 'application-pdf', 'documentos': 'x-office-document',
             'planilhas': 'x-office-spreadsheet', 'apresentacoes': 'x-office-presentation', 'outros': 'unknown'}


def icone_de(mime):
    return mime.replace('/', '-')


# ---------------------------------------------------------------- datas e etiquetas

class _Statx(ctypes.Structure):
    # struct statx do Linux: só os campos até stx_btime interessam
    _fields_ = [('mask', ctypes.c_uint32), ('blksize', ctypes.c_uint32), ('attributes', ctypes.c_uint64),
                ('nlink', ctypes.c_uint32), ('uid', ctypes.c_uint32), ('gid', ctypes.c_uint32),
                ('mode', ctypes.c_uint16), ('_p0', ctypes.c_uint16), ('ino', ctypes.c_uint64),
                ('size', ctypes.c_uint64), ('blocks', ctypes.c_uint64), ('attributes_mask', ctypes.c_uint64),
                ('atime_s', ctypes.c_int64), ('atime_ns', ctypes.c_uint32), ('_p1', ctypes.c_int32),
                ('btime_s', ctypes.c_int64), ('btime_ns', ctypes.c_uint32), ('_p2', ctypes.c_int32),
                ('_resto', ctypes.c_uint8 * 200)]


_libc = None


def criacao(c, st):
    """Data de criação (statx btime); sem ela, a modificação."""
    global _libc
    try:
        if _libc is None:
            _libc = ctypes.CDLL(ctypes.util.find_library('c') or 'libc.so.6', use_errno=True)
        sx = _Statx()
        # AT_FDCWD=-100, AT_SYMLINK_NOFOLLOW=0x100, STATX_BTIME=0x800
        if _libc.statx(-100, os.fsencode(c), 0x100, 0x800, ctypes.byref(sx)) == 0 and sx.mask & 0x800 \
                and sx.btime_s > 0:
            return float(sx.btime_s)
    except (OSError, AttributeError, TypeError):
        pass
    return st.st_mtime


def recentes():
    """Últimas aberturas registradas pelos apps (recently-used.xbel): {caminho: segundos}."""
    r = {}
    d = os.environ.get('XDG_DATA_HOME') or os.path.expanduser('~/.local/share')
    try:
        with open(os.path.join(d, 'recently-used.xbel'), encoding='utf-8', errors='replace') as f:
            t = f.read()
    except OSError:
        return r
    for m in re.finditer(r'<bookmark\s+href="file://([^"]+)"[^>]*?visited="([^"]+)"', t):
        try:
            v = datetime.strptime(m.group(2)[:19], '%Y-%m-%dT%H:%M:%S').timestamp()
        except ValueError:
            continue
        r[unquote(m.group(1))] = v
    return r


def etiquetas(c):
    try:
        v = os.getxattr(c, 'user.xdg.tags').decode('utf-8', 'replace')
    except (OSError, AttributeError):
        return []
    return [x for x in v.split(',') if x]


def faixa_data(ts, agora_=None):
    """(ordem, nome) da faixa de data, como no Finder: Hoje, Ontem, Últimos 7 Dias, Últimos 30 Dias, os meses
    deste ano e depois os anos."""
    hoje = datetime.fromtimestamp(agora_ if agora_ is not None else agora()).date()
    d = datetime.fromtimestamp(ts).date()
    dias = (hoje - d).days
    if dias <= 0:
        return (0, 'Hoje')
    if dias == 1:
        return (1, 'Ontem')
    if dias < 7:
        return (2, 'Últimos 7 Dias')
    if dias < 30:
        return (3, 'Últimos 30 Dias')
    if d.year == hoje.year:
        return (10 + (12 - d.month), MESES[d.month - 1])
    return (100 + (hoje.year - d.year), str(d.year))


# ---------------------------------------------------------------- miniaturas (cache do freedesktop)

def miniatura(c, mime):
    """Uma imagem pronta para a pilha: a miniatura do cache (a que o Plasma e o app Arquivos gravam) ou, para
    imagens não muito grandes, o próprio arquivo. '' se não houver."""
    cache = os.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache')
    for u in ('file://' + quote(c), 'file://' + quote(c, safe="/!$&'()*+,;=:@~")):
        h = hashlib.md5(u.encode()).hexdigest()
        for t in ('x-large', 'large', 'normal'):
            p = os.path.join(cache, 'thumbnails', t, h + '.png')
            if os.path.isfile(p):
                return p
    if mime.startswith('image/') and mime not in ('image/heic', 'image/x-xcf', 'image/vnd.adobe.photoshop'):
        try:
            if os.path.getsize(c) < 25 * 1024 * 1024:
                return c
        except OSError:
            pass
    return ''


# ---------------------------------------------------------------- agrupar

def listar(pasta):
    """Arquivos que entram nas pilhas: [(nome, caminho, stat)]. Pastas, .desktop e ocultos ficam fora."""
    r = []
    try:
        nomes = os.listdir(pasta)
    except OSError:
        return r
    for n in nomes:
        if n.startswith('.') or n.endswith('.desktop') or n.endswith('~') or n.endswith('.part'):
            continue
        c = os.path.join(pasta, n)
        try:
            if os.path.isdir(c):
                continue
            st = os.stat(c)
        except OSError:
            continue
        r.append((n, c, st))
    return r


def chave_e_data(modo, n, c, st, rec):
    """(chave do grupo, nome do grupo, ordem do grupo, data do item) para um arquivo."""
    if modo == 'tipo':
        k = tipo_de(n)
        return k, NOMES_TIPOS[k], ORDEM_TIPOS[k], st.st_mtime
    if modo == 'etiquetas':
        e = etiquetas(c)
        if not e:
            return 'sem-etiquetas', 'Sem Etiquetas', 10 ** 6, st.st_mtime
        return 'etiqueta:' + e[0], e[0], _ordem_etiqueta(e[0]), st.st_mtime
    if modo == 'abertura':
        ts = max(rec.get(c, 0), st.st_atime)
    elif modo == 'adicao':
        ts = st.st_ctime        # no Linux, mover para a pasta muda o ctime: é o mais perto da "Data de Adição"
    elif modo == 'criacao':
        ts = criacao(c, st)
    else:
        ts = st.st_mtime
    o, nome = faixa_data(ts)
    return 'data:' + nome, nome, o, ts


def _ordem_etiqueta(nome):
    cores = ['Vermelho', 'Laranja', 'Amarelo', 'Verde', 'Azul', 'Roxo', 'Cinza']
    return cores.index(nome) if nome in cores else 100


def agrupar(pasta, modo='tipo', minimo=MINIMO):
    """As pilhas da pasta: lista de dicionários (chave, nome, total, itens, topo), já na ordem de exibição."""
    modo = modo if modo in NOMES_MODOS else 'tipo'
    rec = recentes() if modo == 'abertura' else {}
    grupos = {}
    for n, c, st in listar(pasta):
        k, nome, ordem, ts = chave_e_data(modo, n, c, st, rec)
        g = grupos.setdefault(k, {'chave': k, 'nome': nome, 'ordem': ordem, 'arqs': []})
        g['arqs'].append((ts, n, c))
    pilhas = []
    for g in grupos.values():
        if len(g['arqs']) < minimo:
            continue
        g['arqs'].sort(key=lambda x: (-x[0], x[1].lower()))     # o mais novo em cima
        topo = []
        for ts, n, c in g['arqs'][:TOPO]:
            m = mime_de(c)
            topo.append({'nome': n, 'url': url_de(c), 'icone': icone_de(m), 'generico': GENERICOS[tipo_de(n, m)],
                         'mini': miniatura(c, m)})
        pilhas.append({'chave': g['chave'], 'nome': g['nome'], 'total': len(g['arqs']),
                       'itens': [n for _, n, _ in g['arqs']], 'topo': topo, '_ordem': g['ordem']})
    pilhas.sort(key=lambda p: (p['_ordem'], p['nome'].lower()))
    for p in pilhas:
        del p['_ordem']
    return pilhas


def resposta(pasta, modo):
    p = agrupar(pasta, modo)
    corpo = json.dumps({'modo': modo, 'pasta': pasta, 'pilhas': p}, ensure_ascii=False, sort_keys=True)
    h = hashlib.sha1(corpo.encode()).hexdigest()[:16]
    return json.dumps({'hash': h, 'modo': modo, 'pasta': pasta, 'pilhas': p}, ensure_ascii=False), h


def padrao_filtro(nomes):
    """O filtro do modelo da Mesa (FolderModel: curingas separados por espaço, sem maiúsculas). Espaço e os
    curingas do nome viram '?' (a Mesa faz o mesmo no MacPilhas.qml; o teste confere)."""
    return ' '.join(re.sub(r'[\[\]*?\\ ]', '?', n.lower()) for n in nomes)


# ---------------------------------------------------------------- esperar mudanças (inotify, sem consultar)

IN_MODIFY, IN_ATTRIB, IN_CLOSE_WRITE = 0x2, 0x4, 0x8
IN_MOVED_FROM, IN_MOVED_TO, IN_CREATE, IN_DELETE = 0x40, 0x80, 0x100, 0x200
IN_DELETE_SELF, IN_MOVE_SELF = 0x400, 0x800
MASCARA = IN_ATTRIB | IN_CLOSE_WRITE | IN_MOVED_FROM | IN_MOVED_TO | IN_CREATE | IN_DELETE | IN_DELETE_SELF \
    | IN_MOVE_SELF


class Vigia:
    """inotify de algumas pastas, pela libc (sem pacotes a mais). esperar() devolve True quando algo mudou."""

    def __init__(self, pastas, mascara=MASCARA):
        self.libc = ctypes.CDLL(ctypes.util.find_library('c') or 'libc.so.6', use_errno=True)
        self.fd = self.libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
        if self.fd < 0:
            raise OSError(ctypes.get_errno(), 'inotify_init1')
        self.pastas = {}
        for p in pastas:
            w = self.libc.inotify_add_watch(self.fd, os.fsencode(p), mascara)
            if w >= 0:
                self.pastas[w] = p

    def ler(self):
        """Eventos pendentes: [(pasta, nome, máscara)]."""
        r = []
        while True:
            try:
                dados = os.read(self.fd, 65536)
            except BlockingIOError:
                return r
            except OSError:
                return r
            if not dados:
                return r
            i = 0
            while i + 16 <= len(dados):
                w, m, _, n = struct.unpack_from('iIII', dados, i)
                nome = dados[i + 16:i + 16 + n].split(b'\0', 1)[0].decode('utf-8', 'replace')
                r.append((self.pastas.get(w, ''), nome, m))
                i += 16 + n

    def esperar(self, segundos, calma=0.4):
        """Espera um evento por até `segundos`; junta a rajada (calma) e devolve os eventos (ou [])."""
        p, _, _ = select.select([self.fd], [], [], segundos)
        if not p:
            return []
        ev = self.ler()
        while True:
            p, _, _ = select.select([self.fd], [], [], calma)
            if not p:
                return ev
            ev += self.ler()

    def fechar(self):
        try:
            os.close(self.fd)
        except OSError:
            pass


def esperar(pasta, modo, desde, limite=3600, sondar=60):
    """Responde na hora se as pilhas já são outras; senão espera a pasta mudar (ou o limite, para a Mesa
    renovar a chamada). Sai sozinho se a Mesa (o processo pai) sumir."""
    texto, h = resposta(pasta, modo)
    if h != desde:
        return texto
    pai, inicio = os.getppid(), time.time()
    try:
        v = Vigia([pasta])
    except OSError:
        time.sleep(min(limite, 300))
        return resposta(pasta, modo)[0]
    try:
        while time.time() - inicio < limite:
            ev = v.esperar(sondar)
            if os.getppid() != pai:
                return None
            if not ev:
                continue
            if any(m & (IN_DELETE_SELF | IN_MOVE_SELF) for _, _, m in ev):
                return resposta(pasta, modo)[0]
            texto, h = resposta(pasta, modo)
            if h != desde:
                return texto
        return texto
    finally:
        v.fechar()


# ---------------------------------------------------------------- ligar e desligar na Mesa do Plasma

def plasma(script):
    log = os.environ.get('MACBOOK_PLASMA_LOG')
    if log:
        with open(log, 'a') as f:
            f.write(script + '\n')
        return True
    try:
        return subprocess.run(['qdbus', 'org.kde.plasmashell', '/PlasmaShell', 'org.kde.PlasmaShell.evaluateScript',
                               script], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=10,
                              text=True).stdout
    except (OSError, subprocess.SubprocessError):
        return False


def script_usar(valor):
    """valor: True, False ou None (alternar, pelo estado da primeira Mesa)."""
    if valor is None:
        v = ('var ds = desktops(); var novo = true;'
             'if (ds.length) { ds[0].currentConfigGroup = ["General"]; var a = ds[0].readConfig("macPilhas");'
             ' novo = !(a === true || a === "true"); }')
    else:
        v = 'var ds = desktops(); var novo = %s;' % ('true' if valor else 'false')
    return v + ' ds.forEach(function(d){ d.currentConfigGroup = ["General"]; d.writeConfig("macPilhas", novo); });' \
               ' print(novo);'


def script_agrupar(modo):
    return ('desktops().forEach(function(d){ d.currentConfigGroup = ["General"]; '
            'd.writeConfig("macPilhasAgrupar", "%s"); });' % modo)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    op = {'pasta': None, 'agrupar': 'tipo'}
    i, acao, valor = 0, None, None
    while i < len(argv):
        a = argv[i]
        prox = argv[i + 1] if i + 1 < len(argv) else None
        if a in ('--pasta', '--agrupar') and prox is not None:
            op[a[2:]] = prox
            i += 1
        elif a in ('--esperar', '--usar', '--agrupar-mesa') and prox is not None:
            acao, valor = a[2:], prox
            i += 1
        elif a in ('--json', '--alternar', '--estado', '--version'):
            acao = a[2:]
        elif a in ('--t',):
            i += 1
        i += 1
    pasta = caminho_de_url(op['pasta']) if op['pasta'] else pasta_mesa()
    modo = op['agrupar'] if op['agrupar'] in NOMES_MODOS else 'tipo'
    if acao == 'version':
        print(f'macbook-pilhas {VERSAO}')
    elif acao == 'json':
        print(resposta(pasta, modo)[0])
    elif acao == 'esperar':
        t = esperar(pasta, modo, valor)
        if t is None:
            return 1
        print(t, flush=True)
    elif acao in ('alternar', 'usar'):
        plasma(script_usar(None if acao == 'alternar' else valor in ('sim', '1', 'true')))
    elif acao == 'agrupar-mesa':
        if valor not in NOMES_MODOS:
            print('modos: ' + ' '.join(NOMES_MODOS), file=sys.stderr)
            return 2
        plasma(script_agrupar(valor))
    elif acao == 'estado':
        r = plasma('var ds = desktops(); if (ds.length) { ds[0].currentConfigGroup = ["General"];'
                   ' print("usar=" + ds[0].readConfig("macPilhas") + "\\nagrupar=" + ds[0].readConfig("macPilhasAgrupar")); }')
        print((r or '').strip() if isinstance(r, str) else '')
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
