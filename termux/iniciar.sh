#!/data/data/com.termux/files/usr/bin/bash
# Mantém o Radar rodando no celular: segura o processador acordado e
# reinicia sozinho se o programa fechar por qualquer motivo.
set -e
cd "$(dirname "$(readlink -f "$0")")/.."
mkdir -p data
set +e   # daqui em diante erros não param o script

termux-wake-lock          # impede o Android de "dormir" o Termux
export NO_BROWSER=1

# --- Acesso pela rede local (outros celulares / PC na mesma rede Wi-Fi) ---
# Descomente e ajuste as duas linhas abaixo para habilitar o acesso remoto.
# DASHBOARD_PASSWORD é obrigatório quando HOST=0.0.0.0.
#
# export HOST=0.0.0.0
# export DASHBOARD_PASSWORD=sua_senha_aqui
#
# IMPORTANTE: se você já tinha segredos salvos no .env antes de definir
# DASHBOARD_PASSWORD, o bloco abaixo evita o erro "InvalidToken" mantendo
# a chave de criptografia original do arquivo .radar-config.key.
if [ -n "$DASHBOARD_PASSWORD" ] && [ -f ".radar-config.key" ] && [ -z "$CONFIG_ENCRYPTION_KEY" ]; then
    export CONFIG_ENCRYPTION_KEY
    CONFIG_ENCRYPTION_KEY=$(cat .radar-config.key)
fi

while true; do
  # Log com no máximo ~5 MB para não encher o celular
  if [ -f data/radar.log ] && [ "$(wc -c < data/radar.log)" -gt 5000000 ]; then
    tail -c 1000000 data/radar.log > data/radar.log.tmp && mv data/radar.log.tmp data/radar.log
  fi
  echo "$(date '+%F %T') Iniciando Radar..." | tee -a data/radar.log
  python main.py 2>&1 | tee -a data/radar.log
  echo "$(date '+%F %T') Radar fechou. Reiniciando em 10 s..." | tee -a data/radar.log
  sleep 10
done
