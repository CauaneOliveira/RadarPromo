<div align="center">
  <img src="static/icon.png" alt="Radar de Ofertas" width="120">
</div>

# Radar de Ofertas

Monitora vários canais públicos de promoção no Telegram e avisa no seu bot privado quando aparece um dos produtos que você cadastrou. O Nintendo Switch 2 vem cadastrado como exemplo.

## O que faz
- Monitora quantos canais você quiser ao mesmo tempo (aba **Canais**).
- Cada produto tem palavras obrigatórias, palavras proibidas (para cortar acessórios) e um preço máximo opcional (aba **Produtos**).
- Extrai o preço (prefere o valor depois de "por" e ignora parcelas como "10x de") e o primeiro link externo.
- Envia a mensagem original, o link de compra e o link da publicação.
- Não repete avisos: cada mensagem de cada canal é notificada uma vez só (SQLite).
- Ofertas arquivadas manualmente servem como referência: mensagens com pelo menos 90% de semelhança para o mesmo produto são arquivadas automaticamente. As tags distinguem arquivos manuais e automáticos, e eles podem ser restaurados em **Ver ignoradas**.

### Como escrever as regras de um produto
- **Palavras obrigatórias**, separadas por vírgula: todas precisam aparecer. Use `/` para alternativas.
  Ex.: `iphone 15/iphone15, 128gb` aceita "iPhone 15 128 GB" e "iphone15 128gb".
- **Palavras proibidas**: se qualquer uma aparecer, a mensagem é ignorada. Ex.: `capa, película, pro, plus`.
- A comparação ignora maiúsculas, acentos e espaços entre números e letras.
- Use as mensagens de exemplo no cadastro do produto para conferir se as regras identificam corretamente as ofertas.

## Pré-requisitos
- Python 3.10+
- Conta Telegram que consegue abrir os canais que serão monitorados.
- API ID e API Hash em https://my.telegram.org
- Bot criado com `@BotFather`.

## Uso local (com painel)
1. Instale as dependências: `pip install -r requirements.txt`.
2. Execute `python main.py`. O painel abre em http://127.0.0.1:8080.
3. Na aba **Configuração**, siga os 3 passos: API do Telegram, login por código e bot.
   Os dados ficam salvos em `.env` (ignorado pelo git).
4. Clique em **Iniciar monitor**. As ofertas aparecem na aba **Ofertas** e chegam ao seu bot.
5. Use **Testar filtro** para ver como uma mensagem seria interpretada.

Os scripts `generate_session.py` e `get_chat_id.py` continuam disponíveis para quem prefere o terminal.

## Rodar no celular Android (24 h ligado)
O Radar roda no próprio celular pelo **Termux**. Só funciona no Android: o iPhone não deixa programas ficarem rodando em segundo plano.

O monitor se recupera sozinho das quedas de rede comuns no celular (troca de Wi‑Fi/4G, modo economia):
- reconecta automaticamente, com espera crescente (5 s até 5 min);
- a cada 3 min confere se o Telegram ainda responde e, se não, força a reconexão;
- quando volta, confere as mensagens publicadas enquanto esteve offline e avisa as ofertas que perdeu, sem repetir as que já avisou;
- o `termux/iniciar.sh` reabre o programa se ele fechar.

### 1. Instale os apps (pelo F-Droid, não pela Play Store)
- **Termux** e **Termux:Boot**, os dois do F-Droid (https://f-droid.org). Precisam vir da mesma loja.
- Abra o Termux:Boot uma vez, para o Android liberar o início automático.

### 2. Copie o projeto para o celular
Copie a pasta inteira, **incluindo** `.env`, `.radar-config.key` e `data/offers.db`. Assim a configuração do PC já vem pronta. O `.env` só funciona junto com o `.radar-config.key`.
Exemplo: passe a pasta para `Download` do celular (cabo USB ou app do OneDrive) e, no Termux:
```
termux-setup-storage
cp -r ~/storage/downloads/radar_switch2 ~/
cd ~/radar_switch2
```
A pasta precisa ficar dentro do Termux (`~/`), não no armazenamento compartilhado.

### 3. Instale e ligue
```
bash termux/instalar.sh
bash termux/iniciar.sh
```
O painel abre no navegador do celular em http://127.0.0.1:8080. Se não copiou o `.env`, refaça a aba **Configuração** por lá.

### 4. Impeça o Android de matar o Radar
- **Configurações → Apps → Termux → Bateria → Sem restrições** (ou "Não otimizar").
- Deixe a notificação do Termux aberta, com **Acquire wakelock** ativo (o `iniciar.sh` já liga).
- Xiaomi/Redmi: ative também **Início automático** e trave o Termux nos apps recentes (cadeado).
- Samsung: tire o Termux de **Apps em suspensão**.
- Deixe o celular no carregador e no Wi‑Fi.

Ao reiniciar o celular, o Termux:Boot liga o Radar sozinho. Os logs ficam em `data/radar.log`.
Para parar: abra o Termux e aperte `Ctrl+C` duas vezes (ou toque em **Exit** na notificação).

Quer abrir o painel pelo PC na mesma rede Wi‑Fi? Antes de iniciar, rode `export HOST=0.0.0.0 DASHBOARD_PASSWORD=uma_senha_forte` e acesse `http://IP-do-celular:8080`.

## Deploy na Railway
1. Suba estes arquivos para um repositório privado no GitHub.
2. Na Railway, crie um projeto a partir do repositório.
3. Configure as variáveis `TG_API_ID`, `TG_API_HASH`, `TG_SESSION`, `BOT_TOKEN` e `BOT_CHAT_ID`. Canais e produtos são cadastrados no painel e ficam salvos no banco (no Volume).
4. Adicione um Volume persistente e monte em `/data`.
5. Defina também `HOST=0.0.0.0` e `DASHBOARD_PASSWORD` (o painel pede essa senha; sem ela, as alterações remotas ficam bloqueadas). O comando é `python main.py` (Procfile incluído).
6. Faça deploy e confira os logs.

## Segurança
- A aba **Configuração** pede uma senha, que você cria no primeiro acesso. Ela é guardada como hash no banco, e a aba se bloqueia sozinha após 15 min sem uso. Esqueceu a senha? Pare o app e rode `python main.py --reset-senha`.
- Nunca publique `.env`, `TG_SESSION`, `TG_API_HASH` ou `BOT_TOKEN`.
- Os segredos salvos pela interface são cifrados no `.env`. O Radar usa `CONFIG_ENCRYPTION_KEY`, depois `DASHBOARD_PASSWORD`, ou cria uma chave local em `.radar-config.key`.
- Não envie esses segredos aqui no ChatGPT.
- A StringSession equivale a uma credencial de acesso à sua conta Telegram. Proteja-a como uma senha.
- Recomenda-se usar uma conta Telegram secundária dedicada ao monitoramento.
- O monitor só lê mensagens que a conta autenticada consegue acessar.
- Respeite os termos do Telegram e as regras do canal.

## Limitações
- O parser pega um preço e o primeiro link externo; mensagens muito diferentes podem exigir ajuste nas regras.
- Mensagens sem preço identificado são avisadas mesmo quando o produto tem preço máximo.
- Links de afiliados podem redirecionar; o sistema não valida estoque, preço final ou segurança da loja.
