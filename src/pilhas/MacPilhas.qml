// Pilhas na Mesa, como no macOS (Usar Pilhas, ⌃⌘0). Projeto Pomar OS.
// Entra na cópia da Mesa do Plasma (org.kde.desktopcontainment) por macbook-menus-plasma (extra pilhas.py).
// - As pilhas ficam numa coluna à direita, como no Finder; a grade dos ícones da Mesa se afasta delas.
// - Os arquivos que estão em pilhas somem da grade (filtro do próprio modelo da Mesa: "esconder os que casam").
// - Clique: a pilha abre no lugar (os arquivos voltam à grade); outro clique fecha.
// - Dois dedos (rolagem) sobre a pilha folheiam as miniaturas.
// - Quem agrupa é o macbook-pilhas (JSON); ele só responde quando a pasta muda (inotify, sem consultar).
import QtQuick 2.15
import QtGraphicalEffects 1.15

import org.kde.plasma.plasmoid 2.0
import org.kde.plasma.core 2.0 as PlasmaCore
import org.kde.plasma.components 2.0 as PlasmaComponents

Item {
    id: pilhas

    property Item vista: null              // o FolderView da Mesa
    property bool conteiner: false
    readonly property bool ativa: conteiner && plasmoid.configuration.macPilhas === true
    readonly property string agrupar: plasmoid.configuration.macPilhasAgrupar || "tipo"
    property var lista: []                 // as pilhas, do macbook-pilhas
    property var abertas: ({})             // chave → true
    property string hash: "-"
    property string pasta: ""
    property string fonteAtual: ""
    property string padrao: ""             // filtro da grade: os arquivos das pilhas fechadas

    readonly property real celW: vista ? vista.cellWidth : 100
    readonly property real celH: vista ? vista.cellHeight : 100
    readonly property int tamIcone: vista && vista.view ? vista.view.iconSize : 48
    readonly property int linhas: Math.max(1, Math.floor(height / Math.max(1, celH)))
    readonly property int colunas: lista.length ? Math.ceil(lista.length / linhas) : 0
    readonly property real largura: width

    width: ativa ? colunas * celW : 0
    visible: ativa

    function aspas(s) { return "'" + String(s).replace(/'/g, "'\\''") + "'"; }

    // O mesmo de padrao_filtro() do macbook-pilhas: curingas do Qt (QRegExp Wildcard), separados por espaço
    function escapar(n) { return String(n).toLowerCase().replace(/[\[\]*?\\ ]/g, "?"); }

    function atualizarPadrao() {
        console.log("macbook-pilhas: padrao " + lista.length + " pilhas, abertas " + JSON.stringify(abertas));
        var partes = [];
        var novas = {};
        for (var i = 0; i < lista.length; i++) {
            var p = lista[i];
            if (abertas[p.chave] === true) {
                novas[p.chave] = true;
                continue;
            }
            for (var j = 0; j < p.itens.length; j++) {
                partes.push(escapar(p.itens[j]));
            }
        }
        abertas = novas;
        padrao = partes.join(" ");
    }

    function alternar(chave) {
        var a = {};
        for (var k in abertas) {
            a[k] = abertas[k];
        }
        if (a[chave] === true) {
            delete a[chave];
        } else {
            a[chave] = true;
        }
        abertas = a;
        atualizarPadrao();
    }

    function chamar() {
        if (!ativa) {
            return;
        }
        var cmd = "macbook-pilhas --esperar " + (hash || "-") + " --pasta " + aspas(plasmoid.configuration.url)
            + " --agrupar " + agrupar + " --t " + Date.now();
        fonteAtual = cmd;
        fonte.connectSource(cmd);
    }

    function reiniciar() {
        if (fonteAtual !== "") {
            fonte.disconnectSource(fonteAtual);
            fonteAtual = "";
        }
        hash = "-";
        if (!ativa) {
            lista = [];
            abertas = {};
            padrao = "";
            return;
        }
        chamar();
    }

    onAtivaChanged: reiniciar()
    onAgruparChanged: reiniciar()
    Component.onCompleted: reiniciar()

    PlasmaCore.DataSource {
        id: fonte
        engine: "executable"
        connectedSources: []
        onNewData: {
            disconnectSource(sourceName);
            if (sourceName !== pilhas.fonteAtual) {
                return;               // resposta de uma chamada antiga
            }
            pilhas.fonteAtual = "";
            var t = String(data["stdout"] || "").trim();
            var ok = false;
            if (t !== "") {
                try {
                    var j = JSON.parse(t);
                    pilhas.hash = j.hash;
                    pilhas.pasta = j.pasta;
                    pilhas.lista = j.pilhas;
                    pilhas.atualizarPadrao();
                    ok = true;
                } catch (e) {
                    console.warn("macbook-pilhas: " + e);
                }
            }
            relancar.interval = ok ? 30 : 5000;   // falhou (programa ausente?): tenta de novo sem pressa
            relancar.restart();
        }
    }

    Timer {
        id: relancar
        onTriggered: pilhas.chamar()
    }

    // Menus do Mac (macbook-menu-mesa): da Mesa na área vazia da coluna, dos arquivos na pilha
    PlasmaCore.DataSource {
        id: menu
        engine: "executable"
        connectedSources: []
        onNewData: disconnectSource(sourceName)
        function chamar(args, area, mouse) {
            var g = area.mapToGlobal(mouse.x, mouse.y);
            connectSource("macbook-menu-mesa --x " + Math.round(g.x) + " --y " + Math.round(g.y) + " --id " + plasmoid.id
                          + " --t " + Date.now() + " " + args);
        }
        function mesa(area, mouse) {
            var c = plasmoid.configuration;
            chamar("--mesa --pasta " + pilhas.aspas(c.url) + " --ordem " + c.sortMode + " --tamanho " + c.iconSize
                   + " --espaco " + c.labelWidth + " --previas " + (c.previews ? 1 : 0)
                   + " --pilhas 1 --agrupar " + pilhas.agrupar, area, mouse);
        }
        function itens(p, area, mouse) {
            var u = [];
            for (var i = 0; i < p.itens.length && i < 500; i++) {
                u.push(pilhas.aspas("file://" + encodeURI(pilhas.pasta + "/" + p.itens[i])));
            }
            chamar("--itens " + u.join(" "), area, mouse);
        }
    }

    MouseArea {
        id: fundo
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        onPressed: {
            mouse.accepted = true;
            if (mouse.button === Qt.RightButton) {
                menu.mesa(fundo, mouse);
            }
        }
    }

    Repeater {
        model: pilhas.ativa ? pilhas.lista : []

        delegate: Item {
            id: cel

            property var p: modelData
            readonly property bool aberta: pilhas.abertas[p.chave] === true
            readonly property int n: p.topo.length
            property int indice: 0              // folhear com dois dedos
            property real giro: 0
            readonly property int col: Math.floor(index / pilhas.linhas)
            readonly property int lin: index % pilhas.linhas

            x: pilhas.width - (col + 1) * pilhas.celW
            y: lin * pilhas.celH
            width: pilhas.celW
            height: pilhas.celH

            // destaque ao passar o mouse e quando a pilha está aberta
            Rectangle {
                x: PlasmaCore.Units.smallSpacing
                y: PlasmaCore.Units.smallSpacing
                width: parent.width - 2 * PlasmaCore.Units.smallSpacing
                height: leque.height + rotulo.height + PlasmaCore.Units.smallSpacing * 3
                radius: 8
                color: "white"
                opacity: cel.aberta ? 0.20 : (area.containsMouse ? 0.10 : 0)
                Behavior on opacity { NumberAnimation { duration: 120 } }
            }

            Item {
                id: leque
                width: pilhas.tamIcone
                height: pilhas.tamIcone
                anchors.horizontalCenter: parent.horizontalCenter
                y: PlasmaCore.Units.smallSpacing * 2

                layer.enabled: true
                layer.effect: DropShadow {
                    verticalOffset: 1
                    radius: 6
                    samples: 13
                    spread: 0.05
                    color: "#90000000"
                }

                // até três folhas, levemente abertas em leque (a de cima é a mais nova, ou a folheada)
                Repeater {
                    model: Math.min(3, cel.n)
                    delegate: Item {
                        id: folha
                        readonly property int camada: Math.min(3, cel.n) - 1 - index      // 0 = a de cima
                        readonly property var arq: cel.p.topo[(cel.indice + camada) % cel.n]
                        readonly property bool foto: arq.mini !== ""
                        z: -camada
                        width: leque.width * 0.84
                        height: leque.height * 0.84
                        anchors.centerIn: parent
                        anchors.horizontalCenterOffset: camada === 0 ? 0 : (camada === 1 ? 3 : -3)
                        anchors.verticalCenterOffset: -camada * 2
                        rotation: camada === 0 ? 0 : (camada === 1 ? 7 : -9)
                        Behavior on rotation { NumberAnimation { duration: 140 } }

                        Rectangle {          // moldura branca das fotos
                            visible: folha.foto && img.status === Image.Ready
                            anchors.centerIn: parent
                            width: img.paintedWidth + 4
                            height: img.paintedHeight + 4
                            radius: 3
                            color: "white"
                        }
                        Image {
                            id: img
                            visible: folha.foto
                            anchors.fill: parent
                            anchors.margins: 2
                            source: folha.foto ? "file://" + encodeURI(folha.arq.mini) : ""
                            sourceSize.width: pilhas.tamIcone * 2
                            sourceSize.height: pilhas.tamIcone * 2
                            fillMode: Image.PreserveAspectFit
                            asynchronous: true
                            smooth: true
                        }
                        PlasmaCore.IconItem {
                            id: ic
                            visible: !folha.foto && valid
                            anchors.fill: parent
                            source: folha.foto ? "" : folha.arq.icone
                        }
                        PlasmaCore.IconItem {
                            visible: !folha.foto && !ic.valid
                            anchors.fill: parent
                            source: folha.foto ? "" : folha.arq.generico
                        }
                    }
                }
            }

            // pilha aberta: a setinha para cima, como no Finder
            Rectangle {
                visible: cel.aberta
                width: 18
                height: 18
                radius: 9
                color: "#E6FFFFFF"
                x: leque.x + leque.width - 10
                y: leque.y - 4
                Canvas {
                    anchors.fill: parent
                    onPaint: {
                        var c = getContext("2d");
                        c.reset();
                        c.strokeStyle = "#333333";
                        c.lineWidth = 1.8;
                        c.lineCap = "round";
                        c.lineJoin = "round";
                        c.beginPath();
                        c.moveTo(5.5, 10.5);
                        c.lineTo(9, 7);
                        c.lineTo(12.5, 10.5);
                        c.stroke();
                    }
                }
            }

            Text {
                id: rotulo
                width: parent.width - PlasmaCore.Units.smallSpacing * 4
                font: PlasmaCore.Theme.defaultFont
                lineHeight: 0.92
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.top: leque.bottom
                anchors.topMargin: PlasmaCore.Units.smallSpacing
                horizontalAlignment: Text.AlignHCenter
                elide: Text.ElideRight
                maximumLineCount: 2
                wrapMode: Text.Wrap
                color: "white"
                text: cel.p.nome
                layer.enabled: true
                layer.effect: DropShadow {
                    horizontalOffset: 1
                    verticalOffset: 1
                    radius: 4
                    samples: 9
                    spread: 0.35
                    color: "black"
                }
            }

            MouseArea {
                id: area
                anchors.fill: parent
                hoverEnabled: true
                acceptedButtons: Qt.LeftButton | Qt.RightButton
                // no aperto (como os ícones da Mesa): a Mesa do Plasma pode ficar com o soltar
                onPressed: {
                    mouse.accepted = true;
                    if (mouse.button === Qt.RightButton) {
                        menu.itens(cel.p, area, mouse);
                    } else {
                        console.log("macbook-pilhas: alternar " + cel.p.chave);
                        pilhas.alternar(cel.p.chave);
                    }
                }
                onExited: {
                    cel.indice = 0;
                    cel.giro = 0;
                }
                onWheel: {
                    var d = wheel.pixelDelta.y !== 0 ? wheel.pixelDelta.y * 4 : wheel.angleDelta.y;
                    if (d === 0) {
                        d = wheel.pixelDelta.x !== 0 ? wheel.pixelDelta.x * 4 : wheel.angleDelta.x;
                    }
                    cel.giro += d;
                    while (Math.abs(cel.giro) >= 120 && cel.n > 0) {
                        cel.indice = (cel.indice + (cel.giro > 0 ? 1 : cel.n - 1)) % cel.n;
                        cel.giro += cel.giro > 0 ? -120 : 120;
                    }
                    wheel.accepted = true;
                }
            }
        }
    }
}
