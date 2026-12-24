#!/usr/bin/env bash
# Pilhas como no macOS: na Mesa (Usar Pilhas, Agrupar Pilhas Por, ⌃⌘0) e na Dock (Downloads em Leque, Grade
# ou Lista). Idempotente. Uso (root): instalar.sh [usuário] | instalar.sh --remover [usuário]
# A Mesa ganha as pilhas pelo extra do macbook-menus-plasma (qml-extras/pilhas.py); o Plasma precisa reiniciar
# uma vez para ler a cópia nova do QML (o script avisa). O atalho ⌃⌘0 depende da linha do keyd (INTEGRAR.md).
. "$(cd "$(dirname "$0")/../.." && pwd)/lib.sh"
PI=$ARQ/pilhas
EXTRAS=/usr/local/share/pomar/qml-extras
REMOVER=0
[ "${1:-}" = --remover ] && { REMOVER=1; shift; }
if [ -n "${1:-}" ]; then
  DESKTOP_USER=$1; UHOME=$(getent passwd "$DESKTOP_USER" | cut -d: -f6 || true)
  [ -n "$UHOME" ] || erro "usuário '$DESKTOP_USER' não existe"
fi
P=$(pgrep -u "$DESKTOP_USER" -x plasmashell | head -1 || true)
S=()
if [ -n "$P" ]; then
  amb(){ tr '\0' '\n' < "/proc/$P/environ" | grep -m1 "^$1=" | cut -d= -f2-; }
  S=(env DISPLAY="$(amb DISPLAY)" XAUTHORITY="$(amb XAUTHORITY)" DBUS_SESSION_BUS_ADDRESS="$(amb DBUS_SESSION_BUS_ADDRESS)"
     XDG_RUNTIME_DIR="$(amb XDG_RUNTIME_DIR)" KDE_FULL_SESSION=true KDE_SESSION_VERSION=5 XDG_CURRENT_DESKTOP=KDE)
fi
sess(){ [ -n "$P" ] && como_user "${S[@]}" "$@"; }
menus(){ [ -x /usr/local/sbin/macbook-menus-plasma ] && /usr/local/sbin/macbook-menus-plasma --avisar; }

if [ $REMOVER = 1 ]; then
  sess macbook-pilhas --usar nao >/dev/null 2>&1 || true
  for d in "$UHOME"/.local/share/applications/macbook-pilha-*.desktop; do
    [ -f "$d" ] || continue
    pasta=$(sed -n 's/^X-Pomar-Pilha=//p' "$d")
    [ -n "$pasta" ] || continue
    sess /usr/local/bin/macbook-pilha --remover "$pasta" >/dev/null 2>&1 \
      || como_user /usr/local/bin/macbook-pilha --remover "$pasta" >/dev/null 2>&1 || true
  done
  for k in _k_friendly_name _launch; do
    como_user kwriteconfig5 --file kglobalshortcutsrc --group macbook-pilhas.desktop --key $k --delete || true
  done
  pkill -u "$DESKTOP_USER" -f '/usr/local/bin/macbook-pilha --vigiar' || true
  rm -f "$EXTRAS/pilhas.py" "$EXTRAS/MacPilhas.qml" /usr/local/bin/macbook-pilhas /usr/local/bin/macbook-pilha \
        /usr/local/share/kglobalaccel/macbook-pilhas.desktop /usr/local/share/applications/macbook-pilhas.desktop \
        /etc/xdg/autostart/macbook-pilha-vigia.desktop
  rmdir "$EXTRAS" 2>/dev/null || true
  menus || true
  echo "Pilhas removidas (reinicie o Plasma para a Mesa voltar ao normal)."; exit 0
fi

# 1) Programas: o agrupador da Mesa (sem Qt) e a pilha da Dock
install -Dm755 "$PI/pilhas.py" /usr/local/bin/macbook-pilhas
install -Dm755 "$PI/pilha_dock.py" /usr/local/bin/macbook-pilha
python3 -m py_compile /usr/local/bin/macbook-pilhas /usr/local/bin/macbook-pilha
# 2) A Mesa: o extra do QML (aplicado pelo macbook-menus-plasma, depois do menu do Mac)
install -Dm644 "$PI/pilhas_plasma.py" "$EXTRAS/pilhas.py"
install -Dm644 "$PI/MacPilhas.qml" "$EXTRAS/MacPilhas.qml"
R=0; menus || R=$?
# 3) ⌃⌘0 (o keyd entrega Ctrl+Meta+0): atalho global do Plasma 5.27 pelo .desktop em share/kglobalaccel
install -Dm644 "$PI/macbook-pilhas.desktop" /usr/local/share/applications/macbook-pilhas.desktop
install -Dm644 "$PI/macbook-pilhas.desktop" /usr/local/share/kglobalaccel/macbook-pilhas.desktop
kw kglobalshortcutsrc _k_friendly_name 'Usar Pilhas' macbook-pilhas.desktop
kw kglobalshortcutsrc _launch 'Ctrl+Meta+0,Ctrl+Meta+0,Usar Pilhas' macbook-pilhas.desktop
update-desktop-database -q /usr/local/share/applications || true
# 4) A Dock: Downloads como pilha, antes da Lixeira (uma vez: se o usuário tirar, não volta)
install -Dm644 "$PI/macbook-pilha-vigia.desktop" /etc/xdg/autostart/macbook-pilha-vigia.desktop
if [ ! -f "$UHOME/.config/macbook-pilhas/dock.json" ]; then
  DL=$(como_user xdg-user-dir DOWNLOAD 2>/dev/null || echo "$UHOME/Downloads")
  [ -d "$DL" ] || como_user mkdir -p "$DL"
  if [ -n "$P" ]; then sess /usr/local/bin/macbook-pilha --adicionar "$DL" >/dev/null
  else como_user /usr/local/bin/macbook-pilha --adicionar "$DL" >/dev/null; fi
fi
if [ -n "$P" ]; then
  pkill -u "$DESKTOP_USER" -f '/usr/local/bin/macbook-pilha --vigiar' || true
  sess setsid -f /usr/local/bin/macbook-pilha --vigiar >/dev/null 2>&1 || true
fi
[ "$R" = 10 ] && echo "AVISO: a Mesa ganhou as pilhas; reinicie o Plasma (ou a sessão) para valer."
echo "Pilhas instaladas."
