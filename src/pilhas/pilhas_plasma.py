"""Extra do macbook-menus-plasma: as Pilhas na Mesa (org.kde.desktopcontainment). Projeto Pomar OS.

Instalado em /usr/local/share/pomar/qml-extras/pilhas.py, com o MacPilhas.qml ao lado. Aplicado depois do menu
do Mac (o trecho do FolderView.qml casa com o que o menu do Mac já trocou). Se um trecho mudar numa versão nova
do Plasma, o macbook-menus-plasma deixa só este extra de fora.
"""
import os

_AQUI = os.path.dirname(os.path.abspath(__file__))
MARCA = 'macbook: pilhas'

with open(os.path.join(_AQUI, 'MacPilhas.qml'), encoding='utf-8') as _f:
    QML = _f.read()

TROCAS = {'org.kde.desktopcontainment': {
    'contents/config/main.xml': [
        ("""      <default>desktop:/</default>
    </entry>
""",
         """      <default>desktop:/</default>
    </entry>
    <!-- macbook: pilhas -->
    <entry name="macPilhas" type="Bool">
      <label>Usar Pilhas na Mesa (como no macOS)</label>
      <default>false</default>
    </entry>
    <entry name="macPilhasAgrupar" type="String">
      <label>Agrupar Pilhas Por: tipo, abertura, adicao, modificacao, criacao, etiquetas</label>
      <default>tipo</default>
    </entry>
"""),
    ],
    'contents/ui/FolderViewLayer.qml': [
        # os arquivos que estão em pilhas fechadas somem da grade (esconder os que casam com o filtro)
        ("""        filterMode: plasmoid.configuration.filterMode
        filterPattern: plasmoid.configuration.filterPattern
        filterMimeTypes: plasmoid.configuration.filterMimeTypes
""",
         """        filterMode: macPilhas.ativa ? 2 : plasmoid.configuration.filterMode // macbook: pilhas
        filterPattern: macPilhas.ativa ? macPilhas.padrao : plasmoid.configuration.filterPattern
        filterMimeTypes: macPilhas.ativa ? ["all/all"] : plasmoid.configuration.filterMimeTypes
"""),
        # a grade se afasta da coluna das pilhas
        ("""        anchors.right: parent.right
        anchors.bottom: parent.bottom

        focus: true
""",
         """        anchors.right: parent.right
        anchors.rightMargin: macPilhas.largura // macbook: pilhas
        anchors.bottom: parent.bottom

        focus: true
"""),
        ("""    Component {
        id: labelComponent
""",
         """    // macbook: pilhas
    MacPilhas {
        id: macPilhas
        vista: folderView
        conteiner: root.isContainment && folderView.isRootView
        anchors.top: folderView.top
        anchors.right: parent.right
        anchors.bottom: parent.bottom
    }

    Component {
        id: labelComponent
"""),
    ],
    # o menu do Mac recebe o estado das pilhas (o trecho é o que o menu do Mac já pôs)
    'contents/ui/FolderView.qml': [
        ("""+ " --previas " + (c.previews ? 1 : 0), mouse);""",
         """+ " --previas " + (c.previews ? 1 : 0)
                   + " --pilhas " + (c.macPilhas ? 1 : 0) + " --agrupar " + (c.macPilhasAgrupar || "tipo"), mouse); // macbook: pilhas"""),
    ],
    'contents/ui/MacPilhas.qml': [(None, QML)],
}}
