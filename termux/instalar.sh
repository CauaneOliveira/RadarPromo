#!/data/data/com.termux/files/usr/bin/bash
# Instala o Radar no Termux (Android). Rode uma vez: bash termux/instalar.sh
set -e
cd "$(dirname "$(readlink -f "$0")")/.."
RADAR_DIR="$(pwd)"

echo "==> Atualizando pacotes do sistema..."
pkg update -y

echo "==> Instalando Python e cryptography pelo pkg (binário pré-compilado para Android)..."
# cryptography exige Rust para compilar via pip — usamos o pacote nativo do Termux.
pkg install -y python python-cryptography

echo "==> Instalando bibliotecas Python puras via pip..."
# AIOHTTP_NO_EXTENSIONS=1 e similares evitam compilar extensões C no celular.
export AIOHTTP_NO_EXTENSIONS=1 MULTIDICT_NO_EXTENSIONS=1 YARL_NO_EXTENSIONS=1 \
       FROZENLIST_NO_EXTENSIONS=1 PROPCACHE_NO_EXTENSIONS=1
pip install "telethon>=1.42,<2" "aiohttp>=3.9,<4" "requests>=2.31,<3"

chmod +x termux/iniciar.sh

echo "==> Configurando início automático (precisa do app Termux:Boot)..."
mkdir -p ~/.termux/boot
cat > ~/.termux/boot/radar.sh <<BOOT
#!/data/data/com.termux/files/usr/bin/bash
exec "$RADAR_DIR/termux/iniciar.sh"
BOOT
chmod +x ~/.termux/boot/radar.sh

echo ""
echo "Pronto! Para ligar o Radar agora:  bash termux/iniciar.sh"
echo "Painel no navegador do celular:     http://127.0.0.1:8080"
