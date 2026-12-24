#!/usr/bin/env python3
"""Pilhas na Dock, como no macOS: Downloads (e outras pastas) à direita da Dock, abrindo em Leque, Grade ou Lista.

O item da Dock é um lançador (~/.local/share/applications/macbook-pilha-<nome>.desktop) cujo ícone é a pasta
ou, em "Exibir como Pilha", os arquivos mais recentes empilhados. A Dock (plank, com o patch do projeto) chama:
  macbook-pilha --dock PASTA [ARQUIVO…]   clique: abre a pilha; arquivos soltos no ícone vão para a pasta
  macbook-pilha --menu PASTA              botão direito: Ordenar por, Exibir como, Visualizar conteúdo como…
Outros usos:
  macbook-pilha PASTA [--ver leque|grade|lista]   abre a pilha no ponteiro
  macbook-pilha --icone PASTA                     redesenha o ícone da Dock
  macbook-pilha --adicionar PASTA | --remover PASTA
  macbook-pilha --vigiar                          residente leve (sem Qt): redesenha os ícones quando as pastas
                                                  mudam (inotify)
Preferências: ~/.config/macbook-pilhas/dock.json. Arquivos sempre pelo kioclient5. Arrastar um item da pilha
para outro app leva o arquivo (file://).
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_file_location

VERSAO = '1.0'
AQUI = os.path.dirname(os.path.abspath(__file__))


def _carregar(nome, candidatos):
    for c in candidatos:
        if c and os.path.isfile(c):
            spec = spec_from_file_location(nome, c, loader=SourceFileLoader(nome, c))
            m = module_from_spec(spec)
            spec.loader.exec_module(m)
            return m
    raise ImportError(nome)


# o agrupador da Mesa (sem Qt): inotify, tipos e miniaturas
P = _carregar('pilhas', [os.environ.get('POMAR_PILHAS_MODULO'), os.path.join(AQUI, 'pilhas.py'),
                         '/usr/local/bin/macbook-pilhas'])

ORDENS = [('nome', 'Nome'), ('adicao', 'Data de Adição'), ('modificacao', 'Data de Modificação'),
          ('criacao', 'Data de Criação'), ('tipo', 'Tipo')]
EXIBIR = [('pasta', 'Pasta'), ('pilha', 'Pilha')]
VER = [('leque', 'Leque'), ('grade', 'Grade'), ('lista', 'Lista'), ('auto', 'Automático')]
PADRAO = {'ordem': 'adicao', 'exibir': 'pilha', 'ver': 'auto'}
ICONES_PASTA = {'Downloads': 'folder-download', 'Documentos': 'folder-documents', 'Documents': 'folder-documents',
                'Imagens': 'folder-pictures', 'Música': 'folder-music', 'Vídeos': 'folder-videos',
                'Mesa': 'user-desktop', 'Desktop': 'user-desktop', 'Aplicativos': 'folder-appimage'}
MAX_LEQUE = 15


# ---------------------------------------------------------------- lugares e preferências

def _xdg(var, padrao):
    return os.environ.get(var) or os.path.expanduser(padrao)


def dir_config():
    return os.path.join(_xdg('XDG_CONFIG_HOME', '~/.config'), 'macbook-pilhas')


def dir_cache():
    return os.path.join(_xdg('XDG_CACHE_HOME', '~/.cache'), 'macbook-pilhas')


def dir_apps():
    return os.path.join(_xdg('XDG_DATA_HOME', '~/.local/share'), 'applications')


def dir_lancadores():
    return os.path.join(_xdg('XDG_CONFIG_HOME', '~/.config'), 'plank', 'dock1', 'launchers')


def ler_cfg():
    try:
        with open(os.path.join(dir_config(), 'dock.json'), encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) and isinstance(d.get('pastas'), dict) else {'pastas': {}}
    except (OSError, ValueError):
        return {'pastas': {}}


def gravar_cfg(d):
    os.makedirs(dir_config(), exist_ok=True)
    c = os.path.join(dir_config(), 'dock.json')
    with open(c + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(c + '.tmp', c)


def prefs(pasta):
    r = dict(PADRAO)
    r.update(ler_cfg()['pastas'].get(pasta, {}))
    return r


def definir(pasta, chave, valor):
    d = ler_cfg()
    d['pastas'].setdefault(pasta, dict(PADRAO))[chave] = valor
    gravar_cfg(d)


def slug(pasta):
    import unicodedata
    n = unicodedata.normalize('NFKD', os.path.basename(pasta.rstrip('/'))).encode('ascii', 'ignore').decode()
    b = re.sub(r'[^A-Za-z0-9]+', '-', n).strip('-').lower() or 'pasta'
    return f'{b}-{hashlib.md5(pasta.encode()).hexdigest()[:6]}'


def lancador(pasta):
    return os.path.join(dir_apps(), f'macbook-pilha-{slug(pasta)}.desktop')


def dockitem(pasta):
    return os.path.join(dir_lancadores(), f'98-pilha-{slug(pasta)}.dockitem')


# ---------------------------------------------------------------- conteúdo

def itens(pasta, ordem='adicao'):
    """[{caminho, nome, pasta(bool), mime, data}] na ordem escolhida (as datas, do mais novo para o mais velho)."""
    r = []
    try:
        nomes = os.listdir(pasta)
    except OSError:
        return r
    for n in nomes:
        if n.startswith('.') or n.endswith('.part') or n.endswith('.crdownload'):
            continue
        c = os.path.join(pasta, n)
        try:
            st = os.stat(c)
        except OSError:
            continue
        eh_pasta = os.path.isdir(c)
        mime = 'inode/directory' if eh_pasta else P.mime_de(c)
        if ordem == 'adicao':
            d = st.st_ctime
        elif ordem == 'criacao':
            d = P.criacao(c, st)
        else:
            d = st.st_mtime
        r.append({'caminho': c, 'nome': n, 'pasta': eh_pasta, 'mime': mime, 'data': d})
    if ordem == 'nome':
        r.sort(key=lambda i: i['nome'].lower())
    elif ordem == 'tipo':
        r.sort(key=lambda i: (not i['pasta'], P.tipo_de(i['nome'], i['mime']) if not i['pasta'] else '',
                              os.path.splitext(i['nome'])[1].lower(), i['nome'].lower()))
    else:
        r.sort(key=lambda i: (-i['data'], i['nome'].lower()))
    return r


def modo_visual(ver, n, cabem=MAX_LEQUE):
    """O que "Automático" escolhe: Leque quando cabe, senão Grade (como no Dock do Mac)."""
    if ver in ('leque', 'grade', 'lista'):
        return ver
    return 'leque' if 0 < n <= cabem else 'grade'


def geometria_leque(n, base_x, base_y, passo=56, raio=2600.0):
    """Centros e inclinações do Leque: um arco que sobe da Dock e se curva para a direita, cada vez mais
    inclinado. [(cx, cy, graus)], o primeiro mais perto da Dock. O passo é a distância entre os centros."""
    import math
    r = []
    for i in range(n):
        t = (i + 0.5) * passo / raio
        r.append((base_x + raio * (1 - math.cos(t)), base_y - raio * math.sin(t), math.degrees(t)))
    return r


def grade_dimensoes(n, largura_max, altura_max, cel=(104, 108), margem=18, topo=46, base=54):
    """(colunas, linhas visíveis, largura, altura) do painel da Grade."""
    cw, ch = cel
    col = max(1, min(n if n else 1, int((largura_max - 2 * margem) // cw), 7))
    lin_total = max(1, -(-n // col))
    lin = max(1, min(lin_total, int((altura_max - topo - base) // ch)))
    return col, lin, col * cw + 2 * margem, topo + lin * ch + base


def mover_para(pasta, arquivos):
    """Soltar na pilha: move (mesmo disco) ou copia (outro disco) para a pasta, pelo kioclient5."""
    k = os.environ.get('MACBOOK_KIOCLIENT', 'kioclient5')
    feitos = []
    try:
        dev = os.stat(pasta).st_dev
    except OSError:
        return feitos
    mover, copiar = [], []
    for a in arquivos:
        a = P.caminho_de_url(a) if '://' in a else a
        if not a or not os.path.lexists(a):
            continue
        a, alvo = os.path.abspath(a), os.path.abspath(pasta)
        if os.path.dirname(a) == alvo or alvo == a or alvo.startswith(a + '/'):
            continue                   # já está lá, ou é a própria pasta (ou uma de cima)
        try:
            (mover if os.lstat(a).st_dev == dev else copiar).append(a)
        except OSError:
            continue
    for op, lista in (('move', mover), ('copy', copiar)):
        if lista:
            executar(k, op, *[P.url_de(x) for x in lista], P.url_de(pasta))
            feitos += [(op, x) for x in lista]
    return feitos


def executar(*args):
    """Programa externo, desacoplado (os testes trocam esta função)."""
    try:
        subprocess.Popen(list(args), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return True
    except OSError:
        return False


def abrir(caminho):
    return executar(os.environ.get('MACBOOK_KIOCLIENT', 'kioclient5'), 'exec', P.url_de(caminho))


def mostrar_no_finder(caminho, selecionar=False):
    if selecionar and shutil.which('dbus-send'):
        return executar('dbus-send', '--session', '--dest=org.freedesktop.FileManager1', '--type=method_call',
                        '/org/freedesktop/FileManager1', 'org.freedesktop.FileManager1.ShowItems',
                        f'array:string:{P.url_de(caminho)}', 'string:')
    return executar('arquivos', caminho) if shutil.which('arquivos') else abrir(caminho)


# ---------------------------------------------------------------- Dock (lançador, item do plank)

def nome_visivel(pasta):
    return os.path.basename(pasta.rstrip('/')) or pasta


def escrever_lancador(pasta, icone):
    os.makedirs(dir_apps(), exist_ok=True)
    c = lancador(pasta)
    q = pasta.replace('\\', '\\\\').replace('"', '\\"').replace('%', '%%').replace('$', '\\$').replace('`', '\\`')
    texto = ('[Desktop Entry]\nType=Application\n'
             f'Name={nome_visivel(pasta)}\n'
             f'Comment=Pilha da pasta {nome_visivel(pasta)}\n'
             f'Exec=macbook-pilha --dock "{q}" %U\n'
             f'Icon={icone}\n'
             'NoDisplay=true\nStartupNotify=false\nTerminal=false\n'
             f'X-Pomar-Pilha={pasta}\n')
    try:
        with open(c, encoding='utf-8') as f:
            if f.read() == texto:
                return c
    except OSError:
        pass
    with open(c + '.tmp', 'w', encoding='utf-8') as f:
        f.write(texto)
    os.replace(c + '.tmp', c)
    return c


def icone_atual(pasta):
    try:
        with open(lancador(pasta), encoding='utf-8') as f:
            for linha in f:
                if linha.startswith('Icon='):
                    return linha[5:].strip()
    except OSError:
        pass
    return ''


def icone_pasta(pasta):
    return ICONES_PASTA.get(nome_visivel(pasta), 'folder')


def gsettings_dock(acao, chave, valor=None):
    esquema = 'net.launchpad.plank.dock.settings:/net/launchpad/plank/docks/dock1/'
    if os.environ.get('POMAR_PILHAS_GSETTINGS'):           # testes: um arquivo no lugar do gsettings
        arq = os.environ['POMAR_PILHAS_GSETTINGS']
        if acao == 'get':
            try:
                with open(arq) as f:
                    return f.read().strip()
            except OSError:
                return '@as []'
        with open(arq, 'w') as f:
            f.write(valor)
        return ''
    try:
        args = ['gsettings', acao, esquema, chave] + ([valor] if valor is not None else [])
        return subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return ''


def _lista_gs(t):
    return re.findall(r"'([^']*)'", t or '')


def ordem_com_pilha(itens_dock, nome):
    """A pilha entra logo antes da Lixeira (à direita da Dock, como no Mac); sem Lixeira, no fim."""
    l = [x for x in itens_dock if x != nome]
    lix = [i for i, x in enumerate(l) if 'lixeira' in x or 'trash' in x]
    l.insert(lix[0] if lix else len(l), nome)
    return l


def adicionar(pasta):
    pasta = os.path.abspath(pasta)
    d = ler_cfg()
    d['pastas'].setdefault(pasta, dict(PADRAO))
    gravar_cfg(d)
    escrever_lancador(pasta, icone_atual(pasta) or icone_pasta(pasta))
    os.makedirs(dir_lancadores(), exist_ok=True)
    di = dockitem(pasta)
    nome = os.path.basename(di)
    atual = _lista_gs(gsettings_dock('get', 'dock-items'))
    nova = ordem_com_pilha(atual, nome)
    if nova != atual:                    # vale quando a Dock (re)abrir
        gsettings_dock('set', 'dock-items', '[' + ', '.join(f"'{x}'" for x in nova) + ']')
    if os.path.exists(di):
        return di
    # Com a Dock aberta, o plank põe o item novo no fim: tira a Lixeira, põe a pilha e devolve a Lixeira
    lixeiras = [os.path.join(dir_lancadores(), x) for x in nova[nova.index(nome) + 1:]
                if os.path.isfile(os.path.join(dir_lancadores(), x))] if dock_aberta() else []
    guardadas = []
    for c in lixeiras:
        with open(c, encoding='utf-8') as f:
            guardadas.append((c, f.read()))
        os.unlink(c)
    if guardadas:
        time.sleep(0.6)
    with open(di, 'w', encoding='utf-8') as f:
        f.write(f'[PlankDockItemPreferences]\nLauncher=file://{lancador(pasta)}\n')
    if guardadas:
        time.sleep(0.6)
    for c, texto in guardadas:
        with open(c, 'w', encoding='utf-8') as f:
            f.write(texto)
    return di


def dock_aberta():
    if os.environ.get('POMAR_PILHAS_GSETTINGS'):
        return os.environ.get('POMAR_PILHAS_DOCK_ABERTA') == '1'
    try:
        return subprocess.run(['pgrep', '-u', str(os.getuid()), '-x', 'plank'], stdout=subprocess.DEVNULL).returncode == 0
    except OSError:
        return False


def remover(pasta):
    pasta = os.path.abspath(pasta)
    for c in (dockitem(pasta), lancador(pasta)):
        try:
            os.unlink(c)
        except OSError:
            pass
    d = ler_cfg()
    d['pastas'].pop(pasta, None)
    gravar_cfg(d)
    nome = os.path.basename(dockitem(pasta))
    atual = _lista_gs(gsettings_dock('get', 'dock-items'))
    if nome in atual:
        gsettings_dock('set', 'dock-items', '[' + ', '.join(f"'{x}'" for x in atual if x != nome) + ']')
    for f in os.listdir(dir_cache()) if os.path.isdir(dir_cache()) else []:
        if f.startswith(f'dock-{slug(pasta)}'):
            os.unlink(os.path.join(dir_cache(), f))


# ---------------------------------------------------------------- vigia (sem Qt)

def pastas_fixadas():
    return [p for p in ler_cfg()['pastas'] if os.path.isdir(p) and os.path.exists(lancador(p))]


def vigiar():
    """Redesenha o ícone da pilha (macbook-pilha --icone) quando a pasta muda. Sem consultar de tempos em
    tempos: inotify nas pastas fixadas e na pasta das preferências."""
    os.makedirs(dir_config(), exist_ok=True)
    while True:
        pastas = pastas_fixadas()
        for p in pastas:
            if prefs(p)['exibir'] == 'pilha':
                executar(sys.executable, os.path.abspath(__file__), '--icone', p)
        v = P.Vigia(pastas + [dir_config()])
        try:
            while True:
                ev = v.esperar(3600, calma=1.0)
                if any(p == dir_config() for p, _, _ in ev):
                    break                     # preferências mudaram: refaz a lista
                mudou = {p for p, _, _ in ev if p}
                for p in mudou:
                    if prefs(p)['exibir'] == 'pilha':
                        executar(sys.executable, os.path.abspath(__file__), '--icone', p)
        finally:
            v.fechar()
        time.sleep(0.5)


# ================================================================ a parte com Qt
def qt_main(argv):
    from PyQt5.QtCore import QMimeData, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, QUrl
    from PyQt5.QtGui import (QColor, QCursor, QDrag, QFont, QFontMetrics, QIcon, QImage, QImageReader, QPainter,
                             QPainterPath, QPalette, QPen, QPixmap, QRegion, QTransform)
    from PyQt5.QtWidgets import QAction, QApplication, QMenu, QScrollArea, QWidget

    marca = None
    for c in ('/usr/local/lib/python3/dist-packages', os.path.join(AQUI, '..', 'comum')):
        if os.path.isfile(os.path.join(c, 'marca.py')) and c not in sys.path:
            sys.path.append(c)
    try:
        import marca
    except ImportError:
        pass
    try:
        import macmenu
        Menu = macmenu.Menu
    except ImportError:
        macmenu, Menu = None, None

    def texto_marca(modelo, padrao):
        return marca.texto(modelo) if marca else padrao

    def escuro():
        try:
            with open(os.path.expanduser('~/.config/macbook-aparencia')) as f:
                return f.read().strip() == 'escuro'
        except OSError:
            return QApplication.palette().color(QPalette.Window).lightness() < 128

    _cache = {}

    def icone(item, lado):
        """Miniatura (cache do freedesktop, ou a própria imagem reduzida) ou o ícone do tipo."""
        chave = (item['caminho'], lado)
        if chave in _cache:
            return _cache[chave]
        px = None
        if not item['pasta']:
            mini = P.miniatura(item['caminho'], item['mime'])
            if mini:
                r = QImageReader(mini)
                r.setAutoTransform(True)
                s = r.size()
                if s.isValid() and s.width() > 0:
                    s.scale(lado * 2, lado * 2, Qt.KeepAspectRatio)
                    r.setScaledSize(s)
                img = r.read()
                if not img.isNull():
                    px = QPixmap.fromImage(img)
        if px is None:
            nomes = [icone_pasta(item['caminho'])] if item['pasta'] else [P.icone_de(item['mime']),
                                                                            P.GENERICOS[P.tipo_de(item['nome'])]]
            ic = QIcon()
            for n in nomes + ['folder' if item['pasta'] else 'unknown']:
                ic = QIcon.fromTheme(n)
                if not ic.isNull():
                    break
            px = ic.pixmap(lado * 2, lado * 2)
        _cache[chave] = px
        return px

    def desenhar_miniatura(p, px, r, foto):
        """Imagem dentro de r, mantendo a proporção; fotos ganham moldura branca e sombra."""
        if px is None or px.isNull():
            return
        s = QSize(px.width(), px.height()).scaled(int(r.width()), int(r.height()), Qt.KeepAspectRatio)
        alvo = QRectF(r.center().x() - s.width() / 2, r.center().y() - s.height() / 2, s.width(), s.height())
        if foto:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 50))
            p.drawRoundedRect(alvo.adjusted(-2, -1, 2, 3), 3, 3)
            p.setBrush(QColor(255, 255, 255))
            p.drawRoundedRect(alvo.adjusted(-2, -2, 2, 2), 3, 3)
        p.drawPixmap(alvo, px, QRectF(px.rect()))

    def eh_foto(item):
        return not item['pasta'] and bool(P.miniatura(item['caminho'], item['mime']))

    def arrastar(widget, item, lado=64):
        md = QMimeData()
        md.setUrls([QUrl.fromLocalFile(item['caminho'])])
        md.setText(item['caminho'])
        d = QDrag(widget)
        d.setMimeData(md)
        px = icone(item, lado)
        if px and not px.isNull():
            d.setPixmap(px.scaled(lado, lado, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            d.setHotSpot(QPoint(lado // 2, lado // 2))
        widget.hide()
        d.exec_(Qt.CopyAction | Qt.MoveAction | Qt.LinkAction, Qt.CopyAction)
        widget.close()

    def borrar(w, r=None):
        """Desfoque atrás (KWin) só em r, como os painéis do macOS; r None: nenhum. O tema (Kvantum) desfoca a
        janela translúcida inteira ao mostrá-la: por isso vale de novo logo depois de aparecer."""
        if QApplication.platformName() != 'xcb' or not shutil.which('xprop'):
            return
        wid = str(int(w.winId()))

        rets = [] if r is None else (list(r.rects()) if isinstance(r, QRegion) else [r])
        valor = ','.join(f'{q.x()},{q.y()},{q.width()},{q.height()}' for q in rets)

        def aplicar():
            if not rets:
                executar('xprop', '-id', wid, '-remove', '_KDE_NET_WM_BLUR_BEHIND_REGION')
            else:
                executar('xprop', '-id', wid, '-f', '_KDE_NET_WM_BLUR_BEHIND_REGION', '32c', '-set',
                         '_KDE_NET_WM_BLUR_BEHIND_REGION', valor)
        aplicar()
        for ms in (60, 400):
            QTimer.singleShot(ms, aplicar)

    def fonte(px, peso=QFont.Normal):
        f = QFont(QApplication.font())
        f.setPixelSize(px)
        f.setWeight(peso)
        return f

    def base_dock():
        """(x do ícone, y logo acima da Dock): o ponteiro está sobre o ícone clicado."""
        c = QCursor.pos()
        tela = QApplication.screenAt(c) or QApplication.primaryScreen()
        g = tela.geometry()
        try:
            lado = int(gsettings_dock('get', 'icon-size').strip() or 48)
        except ValueError:
            lado = 48
        return c.x(), g.bottom() - lado - 22, g

    class Popup(QWidget):
        def __init__(self, pasta, lista):
            super().__init__(None, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
            self.setAttribute(Qt.WA_TranslucentBackground)
            self.setAttribute(Qt.WA_DeleteOnClose)
            self.pasta, self.lista = pasta, lista
            self.setMouseTracking(True)
            self.sob, self.apertado, self.inicio = -1, -1, None

        def keyPressEvent(self, e):
            if e.key() == Qt.Key_Escape:
                self.close()

        def alvo(self, pos):
            return -1

        def ativar(self, i):
            pass

        def mouseMoveEvent(self, e):
            if isinstance(self.apertado, int) and self.apertado >= 0 and self.inicio is not None and \
                    (e.pos() - self.inicio).manhattanLength() > QApplication.startDragDistance():
                i, self.apertado = self.apertado, -1
                if i < len(self.lista):
                    arrastar(self, self.lista[i])
                return
            i = self.alvo(e.pos())
            if i != self.sob:
                self.sob = i
                self.update()

        def mousePressEvent(self, e):
            if not self.rect().contains(e.pos()):
                self.close()
                return
            self.apertado, self.inicio = self.alvo(e.pos()), e.pos()

        def mouseReleaseEvent(self, e):
            i = self.alvo(e.pos())
            if i is not None and i != -1 and i == self.apertado:
                self.ativar(i)
            self.apertado = -1

    class Leque(Popup):
        """O arco de ícones com os nomes à esquerda; no alto, "Abrir no Finder" (e "Mais N…" se não couber)."""
        LADO, PASSO = 48, 56

        def __init__(self, pasta, lista, bx, by, tela):
            cabem = max(1, min(MAX_LEQUE, int((by - tela.top() - 70) // self.PASSO) - 1))
            self.mais = max(0, len(lista) - cabem)
            super().__init__(pasta, lista[:cabem])
            n = len(self.lista) + 1                                  # +1: "Abrir no Finder"
            pos = geometria_leque(n, bx, by, self.PASSO)
            fm = QFontMetrics(fonte(13, QFont.Medium))
            self.rotulos = [it['nome'] for it in self.lista]
            ab = texto_marca('Abrir {no:finder}', 'Abrir nos Arquivos')
            self.rotulos.append(f'Mais {self.mais} {texto_marca("{no:finder}", "nos Arquivos")}' if self.mais else ab)
            larg = min(260, max(fm.horizontalAdvance(t) for t in self.rotulos) + 28)
            xs = [x for x, _, _ in pos]
            ys = [y for _, y, _ in pos]
            esq = min(xs) - self.LADO / 2 - larg - 14
            r = QRect(int(esq) - 10, int(min(ys) - self.LADO), int(max(xs) - esq + self.LADO + 30),
                      int(max(ys) - min(ys) + self.LADO * 2))
            r = r.intersected(tela)
            self.setGeometry(r)
            self.pos_ = [(x - r.x(), y - r.y(), a) for x, y, a in pos]
            self.larg, self.fm = larg, fm
            self.aparecer = 0.0
            self.t = QTimer(self, interval=16, timeout=self._animar)
            self.t.start()

        def showEvent(self, e):
            super().showEvent(e)
            borrar(self, None)                                       # o Leque não tem fundo

        def _animar(self):
            self.aparecer = min(1.0, self.aparecer + 0.12)
            if self.aparecer >= 1.0:
                self.t.stop()
            self.update()

        def ret_icone(self, i):
            x, y, _ = self.pos_[i]
            return QRectF(x - self.LADO / 2, y - self.LADO / 2, self.LADO, self.LADO)

        def alvo(self, pos):
            for i in range(len(self.pos_)):
                x, y, a = self.pos_[i]
                if abs(pos.y() - y) < self.PASSO / 2 and x - self.LADO / 2 - self.larg - 14 < pos.x() < x + self.LADO / 2:
                    return i
            return None

        def ativar(self, i):
            self.close()
            if i >= len(self.lista):
                mostrar_no_finder(self.pasta)
            elif self.lista[i]['pasta']:
                mostrar_no_finder(self.lista[i]['caminho'])
            else:
                abrir(self.lista[i]['caminho'])

        def mousePressEvent(self, e):
            if self.alvo(e.pos()) is None:
                self.close()
                return
            super().mousePressEvent(e)

        def paintEvent(self, _):
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            f = fonte(13, QFont.Medium)
            p.setFont(f)
            n = len(self.pos_)
            for i in range(n):
                # aparece de baixo para cima, como o leque do Mac
                k = max(0.0, min(1.0, self.aparecer * (n + 2) / 2 - i * 0.5))
                if k <= 0:
                    continue
                x, y, a = self.pos_[i]
                bx, by = self.pos_[0][0], self.pos_[0][1] + self.PASSO
                cx, cy = bx + (x - bx) * k, by + (y - by) * k
                p.save()
                p.setOpacity(k)
                p.translate(cx, cy)
                p.rotate(a)
                r = QRectF(-self.LADO / 2, -self.LADO / 2, self.LADO, self.LADO)
                if i == self.sob:
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor(255, 255, 255, 60))
                    p.drawRoundedRect(r.adjusted(-5, -5, 5, 5), 10, 10)
                if i < len(self.lista):
                    it = self.lista[i]
                    desenhar_miniatura(p, icone(it, self.LADO), r.adjusted(2, 2, -2, -2), eh_foto(it))
                else:
                    self._abrir_finder(p, r)
                t = self.fm.elidedText(self.rotulos[i], Qt.ElideMiddle, self.larg - 24)
                w = self.fm.horizontalAdvance(t) + 24
                pr = QRectF(-self.LADO / 2 - 10 - w, -12, w, 24)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(10, 132, 255, 235) if i == self.sob else QColor(30, 30, 32, 200))
                p.drawRoundedRect(pr, 12, 12)
                p.setPen(QColor(255, 255, 255))
                p.drawText(pr, Qt.AlignCenter, t)
                p.restore()

        def _abrir_finder(self, p, r):
            """Círculo com a seta (o botão do Mac que abre a pasta)."""
            c = r.center()
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 235))
            p.drawEllipse(c, 18, 18)
            p.setPen(QPen(QColor(60, 60, 64), 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawLine(QPointF(c.x() - 7, c.y()), QPointF(c.x() + 7, c.y()))
            p.drawLine(QPointF(c.x() + 2, c.y() - 5), QPointF(c.x() + 7, c.y()))
            p.drawLine(QPointF(c.x() + 2, c.y() + 5), QPointF(c.x() + 7, c.y()))

    class Grade(Popup):
        """Painel arredondado com a grade de ícones (rola com dois dedos), título e "Abrir no Finder".
        Pastas abrem dentro do próprio painel, com ‹ para voltar."""
        CEL = (104, 108)
        LADO = 64
        TOPO, BASE, MARGEM, SETA = 46, 54, 18, 12

        def __init__(self, pasta, lista, bx, by, tela, ordem):
            super().__init__(pasta, lista)
            self.raiz, self.ordem, self.hist = pasta, ordem, []
            self.bx, self.by, self.tela = bx, by, tela
            self.rolagem = 0.0
            self.esc = escuro()
            self.montar()

        def montar(self):
            n = len(self.lista)
            self.col, self.lin, w, h = grade_dimensoes(n, min(760, self.tela.width() - 40),
                                                       min(620, self.by - self.tela.top() - 20), self.CEL,
                                                       self.MARGEM, self.TOPO, self.BASE)
            h += self.SETA
            x = int(max(self.tela.left() + 8, min(self.bx - w / 2, self.tela.right() - w - 8)))
            self.setGeometry(x, int(self.by - h), w, h)
            self.painel = QRectF(0, 0, w, h - self.SETA)
            self.rolagem = 0.0
            self.update()
            # desfoque só dentro do painel arredondado e da seta (nada de faixa nos cantos ou embaixo)
            borrar(self, QRegion(self.forma().toFillPolygon().toPolygon()))

        def forma(self):
            cam = QPainterPath()
            cam.addRoundedRect(self.painel, 16, 16)
            sx = max(24.0, min(self.painel.width() - 24, self.bx - self.x()))
            seta = QPainterPath()
            seta.moveTo(sx - self.SETA, self.painel.height())
            seta.lineTo(sx, self.painel.height() + self.SETA)
            seta.lineTo(sx + self.SETA, self.painel.height())
            return cam.united(seta)

        def max_rolagem(self):
            linhas = -(-len(self.lista) // self.col)
            return max(0, (linhas - self.lin) * self.CEL[1])

        def area(self):
            return QRectF(self.MARGEM, self.TOPO, self.col * self.CEL[0], self.lin * self.CEL[1])

        def ret_cel(self, i):
            a = self.area()
            return QRectF(a.x() + (i % self.col) * self.CEL[0], a.y() + (i // self.col) * self.CEL[1] - self.rolagem,
                          self.CEL[0], self.CEL[1])

        def ret_finder(self):
            fm = QFontMetrics(fonte(13, QFont.Medium))
            t = texto_marca('Abrir {no:finder}', 'Abrir nos Arquivos') + '  ›'
            w = fm.horizontalAdvance(t) + 28
            return QRectF(self.painel.width() - self.MARGEM - w, self.painel.height() - self.BASE + 13, w, 28), t

        def ret_voltar(self):
            return QRectF(self.MARGEM - 4, 10, 28, 28)

        def alvo(self, pos):
            pt = QPointF(pos)
            if self.ret_finder()[0].contains(pt):
                return 'finder'
            if self.hist and self.ret_voltar().contains(pt):
                return 'voltar'
            if not self.area().contains(pt):
                return None
            for i in range(len(self.lista)):
                if self.ret_cel(i).contains(pt):
                    return i
            return None

        def mousePressEvent(self, e):
            if not self.painel.contains(QPointF(e.pos())):
                self.close()
                return
            super().mousePressEvent(e)
            if not isinstance(self.apertado, int):
                self.apertado = self.alvo(e.pos())

        def mouseMoveEvent(self, e):
            if isinstance(self.apertado, str):
                return
            super().mouseMoveEvent(e)

        def ativar(self, i):
            if i == 'finder':
                self.close()
                mostrar_no_finder(self.pasta)
            elif i == 'voltar':
                self.pasta = self.hist.pop()
                self.lista = itens(self.pasta, self.ordem)
                self.montar()
            elif isinstance(i, int):
                it = self.lista[i]
                if it['pasta']:
                    self.hist.append(self.pasta)
                    self.pasta = it['caminho']
                    self.lista = itens(self.pasta, self.ordem)
                    self.montar()
                else:
                    self.close()
                    abrir(it['caminho'])

        def wheelEvent(self, e):
            d = e.pixelDelta().y() or e.angleDelta().y() / 2
            self.rolagem = max(0.0, min(self.max_rolagem(), self.rolagem - d))
            self.update()

        def paintEvent(self, _):
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            cam = self.forma()
            fundo = QColor(40, 40, 42, 215) if self.esc else QColor(246, 246, 248, 220)
            tinta = QColor(255, 255, 255) if self.esc else QColor(28, 28, 30)
            sub = QColor(255, 255, 255, 150) if self.esc else QColor(0, 0, 0, 140)
            p.fillPath(cam, fundo)
            p.setPen(QPen(QColor(255, 255, 255, 40) if self.esc else QColor(0, 0, 0, 30), 1))
            p.drawPath(cam)
            # título
            p.setFont(fonte(15, QFont.DemiBold))
            p.setPen(tinta)
            p.drawText(QRectF(0, 8, self.painel.width(), 32), Qt.AlignCenter, nome_visivel(self.pasta))
            if self.hist:
                r = self.ret_voltar()
                p.setPen(QPen(sub, 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                c = r.center()
                p.drawLine(QPointF(c.x() + 3, c.y() - 7), QPointF(c.x() - 4, c.y()))
                p.drawLine(QPointF(c.x() - 4, c.y()), QPointF(c.x() + 3, c.y() + 7))
            # grade
            p.save()
            p.setClipRect(self.area().adjusted(-4, -2, 4, 2))
            f = fonte(11)
            fm = QFontMetrics(f)
            p.setFont(f)
            if not self.lista:
                p.setPen(sub)
                p.drawText(self.area(), Qt.AlignCenter, 'Nenhum item')
            for i, it in enumerate(self.lista):
                r = self.ret_cel(i)
                if r.bottom() < self.TOPO - 4 or r.top() > self.area().bottom() + 4:
                    continue
                ri = QRectF(r.center().x() - self.LADO / 2, r.y() + 6, self.LADO, self.LADO)
                if i == self.sob:
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor(255, 255, 255, 30) if self.esc else QColor(0, 0, 0, 22))
                    p.drawRoundedRect(r.adjusted(4, 0, -4, -2), 10, 10)
                desenhar_miniatura(p, icone(it, self.LADO), ri, eh_foto(it))
                p.setPen(tinta)
                tr = QRectF(r.x() + 4, ri.bottom() + 4, r.width() - 8, 32)
                linhas = self._duas_linhas(fm, it['nome'], tr.width())
                p.drawText(tr, Qt.AlignHCenter | Qt.AlignTop, linhas)
            p.restore()
            # barra de rolagem fina
            mr = self.max_rolagem()
            if mr > 0:
                a = self.area()
                h = a.height() * a.height() / (a.height() + mr)
                y = a.y() + (a.height() - h) * self.rolagem / mr
                p.setPen(Qt.NoPen)
                p.setBrush(sub)
                p.drawRoundedRect(QRectF(self.painel.width() - 8, y, 4, h), 2, 2)
            # Abrir no Finder
            r, t = self.ret_finder()
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(10, 132, 255) if self.sob == 'finder' else (QColor(255, 255, 255, 40) if self.esc
                                                                         else QColor(0, 0, 0, 18)))
            p.drawRoundedRect(r, 14, 14)
            p.setFont(fonte(13, QFont.Medium))
            p.setPen(QColor(255, 255, 255) if self.sob == 'finder' else tinta)
            p.drawText(r, Qt.AlignCenter, t)

        @staticmethod
        def _duas_linhas(fm, t, w):
            if fm.horizontalAdvance(t) <= w:
                return t
            # quebra em duas linhas; a segunda corta no meio, como no Finder
            corte = len(t)
            while corte > 1 and fm.horizontalAdvance(t[:corte]) > w:
                corte -= 1
            return t[:corte] + '\n' + fm.elidedText(t[corte:], Qt.ElideMiddle, int(w))

    def menu_lista(pasta, ordem, pai=None, nivel=0):
        """Lista: um menu com ícones; pastas viram submenus (preenchidos ao abrir)."""
        m = QMenu(pai)
        m.setAttribute(Qt.WA_DeleteOnClose, pai is None)
        lst = itens(pasta, ordem)
        for it in lst[:300]:
            ic = QIcon(icone(it, 16))
            if it['pasta'] and nivel < 6:
                s = m.addMenu(ic, it['nome'])
                s.aboutToShow.connect(lambda s=s, c=it['caminho']: _encher(s, c, ordem, nivel + 1))
            else:
                a = m.addAction(ic, it['nome'])
                a.triggered.connect(lambda _=False, c=it['caminho']: abrir(c))
        if not lst:
            a = m.addAction('Nenhum item')
            a.setEnabled(False)
        m.addSeparator()
        a = m.addAction(texto_marca('Abrir {no:finder}', 'Abrir nos Arquivos'))
        a.triggered.connect(lambda: mostrar_no_finder(pasta))
        return m

    def _encher(s, c, ordem, nivel):
        if s.actions():
            return
        sub = menu_lista(c, ordem, s, nivel)
        for a in sub.actions():
            s.addAction(a)

    def abrir_pilha(pasta, ver=None):
        pr = prefs(pasta)
        lista = itens(pasta, pr['ordem'])
        bx, by, tela = base_dock()
        cabem = max(1, min(MAX_LEQUE, int((by - tela.top() - 70) // Leque.PASSO) - 1))
        modo = modo_visual(ver or pr['ver'], len(lista), cabem)
        if modo == 'lista':
            m = menu_lista(pasta, pr['ordem'])
            m.aboutToHide.connect(lambda: QTimer.singleShot(0, QApplication.quit))
            m.popup(QPoint(bx - 20, by - m.sizeHint().height()))
            return m
        if modo == 'leque' and lista:
            w = Leque(pasta, lista, bx, by, tela)
        else:
            w = Grade(pasta, lista, bx, by, tela, pr['ordem'])
        w.destroyed.connect(lambda *_: QTimer.singleShot(0, QApplication.quit))
        w.show()
        w.activateWindow()
        return w

    def menu_direito(pasta):
        pr = prefs(pasta)
        m = Menu('') if Menu else QMenu()
        add = (lambda t, fn=None, marc=None, ativo=True: m.item(t, fn, ativo=ativo, marcado=True if marc else None)) \
            if Menu else (lambda t, fn=None, marc=None, ativo=True: _acao(m, t, fn, marc, ativo))
        sep = m.separador if Menu else m.addSeparator

        def troca(chave, valor):
            definir(pasta, chave, valor)
            if chave in ('exibir', 'ordem'):
                redesenhar_icone(pasta)
        add('Ordenar por', ativo=False)
        for k, t in ORDENS:
            add(t, lambda k=k: troca('ordem', k), pr['ordem'] == k)
        sep()
        add('Exibir como', ativo=False)
        for k, t in EXIBIR:
            add(t, lambda k=k: troca('exibir', k), pr['exibir'] == k)
        sep()
        add('Visualizar conteúdo como', ativo=False)
        for k, t in VER:
            add(t, lambda k=k: troca('ver', k), pr['ver'] == k)
        sep()
        if Menu:
            o = m.submenu('Opções')
            o.item('Remover do Dock', lambda: remover(pasta))
            o.item(texto_marca('Mostrar {no:finder}', 'Mostrar nos Arquivos'),
                   lambda: mostrar_no_finder(pasta, selecionar=True))
        else:
            add('Remover do Dock', lambda: remover(pasta))
        sep()
        add(f'Abrir “{nome_visivel(pasta)}”', lambda: mostrar_no_finder(pasta))
        return m

    def _acao(m, t, fn, marc, ativo):
        a = QAction(t, m)
        a.setEnabled(ativo)
        if marc:
            a.setCheckable(True)
            a.setChecked(True)
        if fn:
            a.triggered.connect(lambda *_: fn())
        m.addAction(a)
        return a

    def desenhar_icone_pilha(pasta, lado=128):
        """O ícone de "Exibir como Pilha": os três primeiros itens empilhados, o primeiro por cima."""
        pr = prefs(pasta)
        lista = itens(pasta, pr['ordem'])[:3]
        img = QImage(lado, lado, QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if not lista:
            QIcon.fromTheme(icone_pasta(pasta), QIcon.fromTheme('folder')).paint(p, QRect(0, 0, lado, lado))
        giros = [(0, 0, 0), (7, 5, -3), (-8, -5, -6)]
        for k in range(len(lista) - 1, -1, -1):
            it = lista[k]
            g, dx, dy = giros[k]
            p.save()
            p.translate(lado / 2 + dx, lado / 2 + dy)
            p.rotate(g)
            r = QRectF(-lado * 0.4, -lado * 0.4, lado * 0.8, lado * 0.8)
            desenhar_miniatura(p, icone(it, lado // 2), r, eh_foto(it))
            p.restore()
        p.end()
        return img, [it['caminho'] + str(int(it['data'])) for it in lista]

    def redesenhar_icone(pasta):
        pr = prefs(pasta)
        if not os.path.exists(lancador(pasta)):
            return None
        if pr['exibir'] == 'pasta':
            escrever_lancador(pasta, icone_pasta(pasta))
            return icone_pasta(pasta)
        img, chave = desenhar_icone_pilha(pasta)
        h = hashlib.md5(('|'.join(chave) + pr['ordem']).encode()).hexdigest()[:10]
        os.makedirs(dir_cache(), exist_ok=True)
        alvo = os.path.join(dir_cache(), f'dock-{slug(pasta)}-{h}.png')
        if not os.path.exists(alvo):
            img.save(alvo + '.tmp.png')
            os.replace(alvo + '.tmp.png', alvo)
        if icone_atual(pasta) != alvo:
            escrever_lancador(pasta, alvo)
        for f in os.listdir(dir_cache()):
            if f.startswith(f'dock-{slug(pasta)}-') and os.path.join(dir_cache(), f) != alvo:
                try:
                    os.unlink(os.path.join(dir_cache(), f))
                except OSError:
                    pass
        return alvo

    # ---- linha de comando
    os.environ.setdefault('XDG_CURRENT_DESKTOP', 'KDE')
    app = QApplication(sys.argv[:1])
    app.setApplicationName('Pilha')
    app.setDesktopFileName('macbook-pilha')
    app.setQuitOnLastWindowClosed(False)
    if macmenu and hasattr(macmenu, 'instalar'):
        pass
    if argv[0] == '--testes':                       # os testes usam as peças com Qt
        return {'Leque': Leque, 'Grade': Grade, 'menu_direito': menu_direito, 'menu_lista': menu_lista,
                'redesenhar_icone': redesenhar_icone, 'abrir_pilha': abrir_pilha, 'app': app}
    if argv[0] == '--icone':
        print(redesenhar_icone(os.path.abspath(argv[1])) or '')
        return 0
    if argv[0] == '--menu':
        pasta = os.path.abspath(argv[1])
        m = menu_direito(pasta)
        bx, by, _ = base_dock()
        m.ensurePolished()
        m.adjustSize()                       # o tamanho só fica certo com o estilo aplicado
        (m.mostrar if hasattr(m, 'mostrar') else m.exec_)(QPoint(bx - 20, by - 6 - m.sizeHint().height()))
        return 0
    pasta = os.path.abspath(argv[1] if argv[0] in ('--dock', '--abrir') else argv[0])
    ver = None
    if '--ver' in argv:
        ver = argv[argv.index('--ver') + 1]
    janela = abrir_pilha(pasta, ver)          # guardada: sem a referência o Python a recolhe na hora
    r = app.exec_()
    del janela
    return r


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__)
        return 2
    if argv[0] == '--version':
        print(f'macbook-pilha {VERSAO}')
        return 0
    if argv[0] == '--vigiar':
        vigiar()
        return 0
    if argv[0] == '--adicionar' and len(argv) > 1:
        print(adicionar(argv[1]))
        executar(sys.executable, os.path.abspath(__file__), '--icone', os.path.abspath(argv[1]))
        return 0
    if argv[0] == '--remover' and len(argv) > 1:
        remover(argv[1])
        return 0
    if argv[0] == '--dock' and len(argv) > 2 and argv[2] != '--ver':     # arquivos soltos no ícone da Dock
        mover_para(os.path.abspath(argv[1]), argv[2:])
        return 0
    if argv[0] in ('--dock', '--menu', '--icone', '--abrir') and len(argv) < 2:
        return 2
    r = qt_main(argv)
    return r if isinstance(r, int) else 0


if __name__ == '__main__':
    sys.exit(main())
