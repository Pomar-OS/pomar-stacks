#!/usr/bin/env python3
"""Testes das Pilhas (Mesa e Dock), sem tela (offscreen), numa casa temporária com Plasma, gsettings e kioclient
falsos. Uso: python3 teste_pilhas.py [macbook-pilhas] [macbook-pilha]    SO=trecho filtra; DEPURAR=1 mostra o erro."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
BASE = Path(tempfile.mkdtemp(prefix='teste-pilhas-'))
MESA = BASE / 'Mesa'
MESA.mkdir()
DL = BASE / 'Downloads'
DL.mkdir()
for k, v in (('HOME', BASE / 'casa'), ('XDG_CONFIG_HOME', BASE / 'config'), ('XDG_DATA_HOME', BASE / 'dados'),
             ('XDG_CACHE_HOME', BASE / 'cache')):
    os.environ[k] = str(v)
    Path(v).mkdir(parents=True, exist_ok=True)
os.environ['MACBOOK_MESA'] = str(MESA)
os.environ['MACBOOK_PLASMA_LOG'] = str(BASE / 'plasma.log')
os.environ['POMAR_PILHAS_GSETTINGS'] = str(BASE / 'dock-items')
os.environ['MACBOOK_KIOCLIENT'] = str(BASE / 'kioclient-falso')
AQUI = Path(__file__).resolve().parent
PI = Path(sys.argv[1]) if len(sys.argv) > 1 else AQUI / 'pilhas.py'
if len(sys.argv) > 2:
    PD = Path(sys.argv[2])
elif len(sys.argv) > 1 and (PI.parent / 'macbook-pilha').is_file():     # instalados: /usr/local/bin
    PD = PI.parent / 'macbook-pilha'
else:
    PD = AQUI / 'pilha_dock.py'
os.environ['POMAR_PILHAS_MODULO'] = str(PI)
casos = []


def caso(f):
    casos.append(f)
    return f


def carregar(nome, c):
    spec = spec_from_file_location(nome, str(c), loader=SourceFileLoader(nome, str(c)))
    m = module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def arq(pasta, nome, dias=0, texto='x'):
    c = pasta / nome
    c.write_text(texto)
    t = time.time() - dias * 86400
    os.utime(c, (t, t))
    return c


def limpar(p):
    for x in p.iterdir():
        shutil.rmtree(x) if x.is_dir() else x.unlink()


def main():
    P = carregar('pilhas', PI)
    D = carregar('pilha_dock', PD)
    chamadas = []
    D.executar = lambda *a: chamadas.append(list(a)) or True

    def log():
        p = BASE / 'plasma.log'
        t = p.read_text() if p.exists() else ''
        p.unlink(missing_ok=True)
        return t

    # ---------------------------------------------------------------- Mesa: agrupar
    @caso
    def tipos_dos_arquivos():
        assert P.tipo_de('Captura de Tela 2026-12-24 às 10.00.00.png') == 'capturas'
        assert P.tipo_de('Gravação de Tela 2026-12-24 às 10.00.00.mp4') == 'capturas'
        assert P.tipo_de('Screenshot_20261224_100000.png') == 'capturas'
        assert P.tipo_de('captura.txt') == 'documentos'          # nome parecido, mas não é imagem
        for n, k in (('foto.JPG', 'imagens'), ('filme.mkv', 'filmes'), ('musica.flac', 'musicas'),
                     ('nota.pdf', 'pdfs'), ('carta.odt', 'documentos'), ('notas.txt', 'documentos'),
                     ('contas.xlsx', 'planilhas'), ('dados.csv', 'planilhas'), ('aula.pptx', 'apresentacoes'),
                     ('slides.key', 'apresentacoes'), ('pacote.zip', 'outros'), ('semextensao', 'outros')):
            assert P.tipo_de(n) == k, (n, P.tipo_de(n), k)

    @caso
    def por_tipo_com_pastas_e_atalhos_fora():
        limpar(MESA)
        for n in ('a.png', 'b.jpg', 'c.pdf', 'd.pdf', 'e.txt', 'Captura de Tela 1.png', 'Captura de Tela 2.png',
                  'só.mp3', 'app.desktop', '.oculto.png'):
            arq(MESA, n)
        (MESA / 'Pasta').mkdir()
        ps = P.agrupar(str(MESA), 'tipo')
        nomes = [p['nome'] for p in ps]
        assert nomes == ['Capturas de Tela', 'Imagens', 'PDFs'], nomes      # 1 item só (txt, mp3) fica solto
        im = ps[1]
        assert sorted(im['itens']) == ['a.png', 'b.jpg'] and im['total'] == 2, im
        assert all(t['url'].startswith('file://') for t in im['topo'])
        assert im['topo'][0]['mini'], im['topo']                     # imagem pequena: o próprio arquivo
        assert ps[2]['topo'][0]['icone'] == 'application-pdf' and ps[2]['topo'][0]['generico'] == 'application-pdf'

    @caso
    def mais_novo_em_cima():
        limpar(MESA)
        arq(MESA, 'velho.pdf', 5)
        arq(MESA, 'novo.pdf', 0)
        arq(MESA, 'meio.pdf', 2)
        assert P.agrupar(str(MESA))[0]['itens'] == ['novo.pdf', 'meio.pdf', 'velho.pdf']

    @caso
    def faixas_de_data_como_no_finder():
        from datetime import datetime
        agora = datetime(2026, 12, 24, 15, 0).timestamp()
        d = lambda *a: datetime(*a).timestamp()
        assert P.faixa_data(d(2026, 12, 24, 1), agora) == (0, 'Hoje')
        assert P.faixa_data(d(2026, 12, 23, 23), agora) == (1, 'Ontem')
        assert P.faixa_data(d(2026, 12, 19), agora)[1] == 'Últimos 7 Dias'
        assert P.faixa_data(d(2026, 12, 1), agora)[1] == 'Últimos 30 Dias'
        assert P.faixa_data(d(2026, 10, 3), agora)[1] == 'Outubro'
        assert P.faixa_data(d(2025, 6, 3), agora)[1] == '2025'
        o = [P.faixa_data(d(*x), agora)[0] for x in ((2026, 12, 24), (2026, 12, 23), (2026, 12, 19), (2026, 12, 1),
                                                     (2026, 10, 3), (2026, 2, 3), (2025, 6, 3), (2019, 1, 1))]
        assert o == sorted(o), o

    @caso
    def por_data_de_modificacao():
        limpar(MESA)
        for n in ('a.txt', 'b.png'):
            arq(MESA, n, 0)
        for n in ('c.txt', 'd.pdf', 'e.zip'):
            arq(MESA, n, 400)
        ps = P.agrupar(str(MESA), 'modificacao')
        assert [p['nome'] for p in ps][0] == 'Hoje' and ps[0]['total'] == 2, ps
        assert len(ps) == 2 and re.fullmatch(r'\d{4}', ps[1]['nome']) and ps[1]['total'] == 3, ps

    @caso
    def por_etiquetas():
        limpar(MESA)
        a, b, c, e = (arq(MESA, n) for n in ('a.txt', 'b.txt', 'c.txt', 'e.txt'))
        try:
            for x in (a, b):
                os.setxattr(x, 'user.xdg.tags', b'Azul')
            os.setxattr(c, 'user.xdg.tags', b'Vermelho,Azul')
        except OSError:
            return                     # sistema de arquivos sem xattr: nada a testar
        ps = P.agrupar(str(MESA), 'etiquetas', minimo=1)
        assert [p['nome'] for p in ps] == ['Vermelho', 'Azul', 'Sem Etiquetas'], [p['nome'] for p in ps]

    @caso
    def resposta_e_filtro_da_mesa():
        limpar(MESA)
        for n in ('Foto [1].png', 'Foto *2*.png', 'Ação?.png'):
            arq(MESA, n)
        t, h = P.resposta(str(MESA), 'tipo')
        j = json.loads(t)
        assert j['hash'] == h and j['pilhas'][0]['nome'] == 'Imagens', j
        f = P.padrao_filtro(j['pilhas'][0]['itens'])
        partes = f.split(' ')
        assert len(partes) == 3 and all(not re.search(r'[\[\]*\s]', x) for x in partes), partes
        # o mesmo que o QML faz (escapar() do MacPilhas.qml)
        qml = (AQUI / 'MacPilhas.qml').read_text()
        assert r'replace(/[\[\]*?\\ ]/g, "?")' in qml and r"re.sub(r'[\[\]*?\\ ]', '?'" in PI.read_text()
        # o curinga casa com o nome original, como no FolderModel (QRegExp Wildcard, minúsculas)
        from fnmatch import fnmatchcase
        for n in j['pilhas'][0]['itens']:
            assert any(fnmatchcase(n.lower(), x) for x in partes), n

    @caso
    def esperar_responde_na_hora_ou_quando_muda():
        limpar(MESA)
        arq(MESA, 'a.pdf')
        arq(MESA, 'b.pdf')
        _, h = P.resposta(str(MESA), 'tipo')
        assert json.loads(P.esperar(str(MESA), 'tipo', 'outro'))['hash'] == h
        # sem mudança: espera; um arquivo novo faz responder
        cmd = [sys.executable, str(PI), '--esperar', h, '--pasta', 'file://' + str(MESA)]
        pr = subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True)
        time.sleep(0.6)
        assert pr.poll() is None, 'respondeu sem mudança'
        arq(MESA, 'c.pdf')
        out, _ = pr.communicate(timeout=8)
        j = json.loads(out)
        assert j['hash'] != h and j['pilhas'][0]['total'] == 3, j

    @caso
    def nova_captura_entra_na_pilha():
        limpar(MESA)
        arq(MESA, 'Captura de Tela 2026-12-24 às 10.00.00.png')
        assert P.agrupar(str(MESA)) == []
        arq(MESA, 'Captura de Tela 2026-12-24 às 10.05.00.png')
        ps = P.agrupar(str(MESA))
        assert ps[0]['nome'] == 'Capturas de Tela' and ps[0]['itens'][0].endswith('10.05.00.png'), ps

    @caso
    def usar_e_agrupar_gravam_na_mesa():
        log()
        P.main(['--alternar'])
        t = log()
        assert 'readConfig("macPilhas")' in t and 'writeConfig("macPilhas", novo)' in t, t
        P.main(['--usar', 'sim'])
        assert 'var novo = true' in log()
        P.main(['--agrupar-mesa', 'criacao'])
        assert 'writeConfig("macPilhasAgrupar", "criacao")' in log()
        assert P.main(['--agrupar-mesa', 'xyz']) == 2

    @caso
    def urls_da_mesa():
        assert P.caminho_de_url('desktop:/') == str(MESA)
        assert P.caminho_de_url('desktop:/a%20b.txt') == str(MESA / 'a b.txt')
        assert P.caminho_de_url('file:///tmp/a%20b') == '/tmp/a b'

    @caso
    def extra_do_qml_casa_com_a_mesa_do_plasma():
        """O extra entra no FolderView/FolderViewLayer/main.xml do Plasma 5.27 (se o pacote existir aqui)."""
        orig = Path('/usr/share/plasma/plasmoids/org.kde.desktopcontainment')
        g = {'__file__': str(AQUI / 'pilhas_plasma.py')}
        exec(compile((AQUI / 'pilhas_plasma.py').read_text(), g['__file__'], 'exec'), g)
        t = g['TROCAS']['org.kde.desktopcontainment']
        assert t['contents/ui/MacPilhas.qml'][0][0] is None and 'MacPilhas' not in t['contents/ui/MacPilhas.qml'][0][1][:10]
        if not orig.is_dir():
            return
        for arq_, lista in t.items():
            if arq_.endswith('MacPilhas.qml') or arq_.endswith('FolderView.qml'):
                continue                      # FolderView.qml: depende do trecho do menu do Mac (testado no VM)
            texto = (orig / arq_).read_text()
            for antes, _ in lista:
                assert texto.count(antes) == 1, (arq_, antes[:60])

    # ---------------------------------------------------------------- Dock
    @caso
    def ordenar_conteudo_da_pasta():
        limpar(DL)
        arq(DL, 'b.txt', 3)
        arq(DL, 'A.pdf', 1)
        arq(DL, 'c.png', 2)
        (DL / 'Pasta').mkdir()
        assert [i['nome'] for i in D.itens(str(DL), 'nome')] == ['A.pdf', 'b.txt', 'c.png', 'Pasta']
        assert [i['nome'] for i in D.itens(str(DL), 'modificacao')][1:] == ['A.pdf', 'c.png', 'b.txt']
        assert D.itens(str(DL), 'tipo')[0]['nome'] == 'Pasta'
        assert all(not i['nome'].startswith('.') for i in D.itens(str(DL)))

    @caso
    def automatico_escolhe_leque_ou_grade():
        assert D.modo_visual('auto', 5) == 'leque'
        assert D.modo_visual('auto', 40) == 'grade'
        assert D.modo_visual('auto', 0) == 'grade'
        assert D.modo_visual('lista', 3) == 'lista'
        assert D.modo_visual('auto', 9, cabem=8) == 'grade'

    @caso
    def geometria_do_leque():
        g = D.geometria_leque(10, 1000, 700, 56)
        assert len(g) == 10
        ys = [y for _, y, _ in g]
        xs = [x for x, _, _ in g]
        an = [a for _, _, a in g]
        assert all(ys[i] > ys[i + 1] for i in range(9)), ys          # sobe
        assert all(xs[i] <= xs[i + 1] for i in range(9)), xs         # curva para a direita
        assert all(an[i] < an[i + 1] for i in range(9)), an          # cada vez mais inclinado
        assert 0 < xs[-1] - 1000 < 120 and an[-1] < 15, (xs[-1], an[-1])
        import math
        passos = [math.hypot(xs[i + 1] - xs[i], ys[i + 1] - ys[i]) for i in range(9)]
        assert all(abs(p - 56) < 1 for p in passos), passos

    @caso
    def dimensoes_da_grade():
        c, l, w, h = D.grade_dimensoes(30, 760, 620)
        assert c == 6 and l == 4 and w == 6 * 104 + 36 and h == 46 + 4 * 108 + 54, (c, l, w, h)
        c, l, w, h = D.grade_dimensoes(3, 760, 620)
        assert c == 3 and l == 1, (c, l)
        c, l, _, _ = D.grade_dimensoes(100, 400, 300)
        assert c == 3 and l == 1, (c, l)

    @caso
    def adicionar_antes_da_lixeira_e_remover():
        (BASE / 'dock-items').write_text("['01-arquivos.dockitem', '05-firefox.dockitem', '99-lixeira.dockitem']")
        di = D.adicionar(str(DL))
        t = (BASE / 'dock-items').read_text()
        nome = os.path.basename(di)
        assert t == f"['01-arquivos.dockitem', '05-firefox.dockitem', '{nome}', '99-lixeira.dockitem']", t
        assert Path(di).read_text() == f'[PlankDockItemPreferences]\nLauncher=file://{D.lancador(str(DL))}\n'
        l = Path(D.lancador(str(DL))).read_text()
        assert os.path.basename(D.lancador(str(DL))).startswith('macbook-pilha-')      # o patch do plank reconhece
        assert f'X-Pomar-Pilha={DL}' in l and 'Exec=macbook-pilha --dock "' in l and '%U' in l, l
        assert 'Icon=folder-download' in l and 'Name=Downloads' in l, l
        D.adicionar(str(DL))                     # de novo: não duplica
        # com a Dock aberta: a Lixeira sai e volta (o plank põe o item novo no fim)
        D.remover(str(DL))
        (Path(D.dir_lancadores()) / '99-lixeira.dockitem').write_text('[PlankDockItemPreferences]\nLauncher=docklet://trash\n')
        os.environ['POMAR_PILHAS_DOCK_ABERTA'] = '1'
        try:
            D.adicionar(str(DL))
        finally:
            del os.environ['POMAR_PILHAS_DOCK_ABERTA']
        lx = Path(D.dir_lancadores()) / '99-lixeira.dockitem'
        assert lx.read_text().endswith('docklet://trash\n') and os.stat(lx).st_mtime >= os.stat(di).st_mtime
        assert (BASE / 'dock-items').read_text().count(nome) == 1
        D.remover(str(DL))
        assert nome not in (BASE / 'dock-items').read_text() and not os.path.exists(di)
        assert not os.path.exists(D.lancador(str(DL)))
        assert D.ordem_com_pilha(['a', 'b'], 'p') == ['a', 'b', 'p']

    @caso
    def preferencias_por_pasta():
        D.definir(str(DL), 'ver', 'grade')
        assert D.prefs(str(DL)) == {'ordem': 'adicao', 'exibir': 'pilha', 'ver': 'grade'}
        assert D.prefs('/outra') == D.PADRAO

    @caso
    def soltar_na_pilha_move_pelo_kioclient():
        limpar(DL)
        chamadas.clear()
        fora = arq(BASE, 'solto.txt')
        D.mover_para(str(DL), [str(fora), 'file://' + str(BASE / 'nao-existe.txt'), str(DL)])
        k = [c for c in chamadas if c[0] == os.environ['MACBOOK_KIOCLIENT']]
        assert k == [[os.environ['MACBOOK_KIOCLIENT'], 'move', 'file://' + str(fora), 'file://' + str(DL)]], k

    # ---------------------------------------------------------------- Dock, com Qt
    Q = D.qt_main(['--testes'])
    from PyQt5.QtCore import QPoint, QRect, Qt
    from PyQt5.QtTest import QTest

    @caso
    def menu_do_botao_direito_como_no_mac():
        D.adicionar(str(DL))
        m = Q['menu_direito'](str(DL))
        acoes = [a.text().split('\t')[0] for a in m.actions() if not a.isSeparator()]
        for x in ('Ordenar por', 'Nome', 'Data de Adição', 'Data de Modificação', 'Data de Criação', 'Tipo',
                  'Exibir como', 'Pasta', 'Pilha', 'Visualizar conteúdo como', 'Leque', 'Grade', 'Lista',
                  'Automático', 'Opções', 'Abrir “Downloads”'):
            assert x in acoes, (x, acoes)
        marcados = [a.text() for a in m.actions() if a.isChecked()]
        assert marcados == ['Data de Adição', 'Pilha', 'Grade'], marcados       # ver=grade do caso anterior
        [a for a in m.actions() if a.text() == 'Leque'][0].trigger()
        assert D.prefs(str(DL))['ver'] == 'leque'
        [a for a in m.actions() if a.text() == 'Pasta'][0].trigger()
        assert 'Icon=folder-download' in Path(D.lancador(str(DL))).read_text()

    @caso
    def icone_de_pilha_com_os_mais_recentes():
        limpar(DL)
        from PyQt5.QtGui import QColor, QImage
        img = QImage(64, 64, QImage.Format_RGB32)
        img.fill(QColor(255, 0, 0))
        img.save(str(DL / 'vermelha.png'))
        D.definir(str(DL), 'exibir', 'pilha')
        alvo = Q['redesenhar_icone'](str(DL))
        assert alvo and alvo.endswith('.png') and os.path.exists(alvo), alvo
        assert f'Icon={alvo}' in Path(D.lancador(str(DL))).read_text()
        im = QImage(alvo)
        assert im.width() == 128 and QColor(im.pixel(64, 64)).red() > 200, QColor(im.pixel(64, 64)).name()
        img.fill(QColor(0, 0, 255))
        img.save(str(DL / 'azul.png'))
        os.utime(DL / 'azul.png', (time.time() + 5, time.time() + 5))
        os.chmod(DL / 'azul.png', 0o644)
        alvo2 = Q['redesenhar_icone'](str(DL))
        assert alvo2 != alvo and not os.path.exists(alvo), (alvo, alvo2)       # o antigo sai do cache

    @caso
    def leque_e_grade_desenham_e_abrem():
        limpar(DL)
        for i in range(6):
            arq(DL, f'arquivo {i}.txt', i)
        (DL / 'Sub').mkdir()
        arq(DL / 'Sub', 'dentro.txt')
        os.utime(DL / 'Sub', (1, 1))          # a pasta fica por último: o 1º item do leque é um arquivo
        lista = D.itens(str(DL), 'modificacao')
        tela = QRect(0, 0, 1280, 800)
        L = Q['Leque'](str(DL), lista, 900, 720, tela)
        assert len(L.pos_) == len(lista) + 1 and L.rotulos[-1].startswith('Abrir'), L.rotulos
        L.show()
        QTest.qWait(400)
        g = L.grab()
        assert not g.isNull() and g.width() == L.width()
        chamadas.clear()
        x, y, _ = L.pos_[0]
        L.ativar(L.alvo(QPoint(int(x), int(y))))
        assert chamadas and chamadas[-1][1] == 'exec', chamadas
        G = Q['Grade'](str(DL), lista, 640, 720, tela, 'nome')
        G.show()
        assert G.width() >= 104 and G.geometry().bottom() <= 720
        # o desfoque fica só na forma do painel e da seta: nem os cantos nem a faixa embaixo do painel
        from PyQt5.QtCore import QPoint as Pt
        from PyQt5.QtGui import QRegion
        reg = QRegion(G.forma().toFillPolygon().toPolygon())
        ph = int(G.painel.height())
        sx = int(max(24, min(G.painel.width() - 24, 640 - G.x())))
        assert reg.contains(Pt(G.width() // 2, ph // 2)) and reg.contains(Pt(sx, ph + 4))
        assert not reg.contains(Pt(1, 1)) and not reg.contains(Pt(4, ph + 6))
        assert not reg.contains(Pt(G.width() - 3, ph + 6)) and len(reg.rects()) > 1
        sub = [i for i, it in enumerate(G.lista) if it['nome'] == 'Sub'][0]
        G.ativar(sub)
        assert G.pasta.endswith('/Sub') and G.hist and [i['nome'] for i in G.lista] == ['dentro.txt']
        G.ativar('voltar')
        assert G.pasta == str(DL)
        G.grab()
        G.close()
        L.close()

    @caso
    def lista_e_um_menu_com_submenus():
        m = Q['menu_lista'](str(DL), 'nome')
        t = [a.text() for a in m.actions() if not a.isSeparator()]
        sub = [a for a in m.actions() if a.text() == 'Sub'][0]
        assert sub.menu() is not None and t[-1].startswith('Abrir') and 'arquivo 0.txt' in t, t
        sub.menu().aboutToShow.emit()
        assert [a.text() for a in sub.menu().actions() if not a.isSeparator()][0] == 'dentro.txt'

    so = os.environ.get('SO', '')
    sel = [c for c in casos if so in c.__name__]
    ok = 0
    for c in sel:
        try:
            c()
            ok += 1
            print(f'OK    pilhas: {c.__name__.replace("_", " ")}')
        except Exception as e:
            print(f'FALHA pilhas: {c.__name__.replace("_", " ")}\n        → {e!r}')
            if os.environ.get('DEPURAR'):
                traceback.print_exc()
    print(f'== Pilhas: {ok}/{len(sel)} OK')
    shutil.rmtree(BASE, ignore_errors=True)
    return 0 if ok == len(sel) else 1


if __name__ == '__main__':
    sys.exit(main())
