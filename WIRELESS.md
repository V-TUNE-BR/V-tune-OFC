# Conexao Wireless (TCP)

Esta opcao permite usar o mesmo protocolo binario da serial via rede (TCP).
O aplicativo funciona como cliente TCP e envia/recebe os mesmos frames.

## Como usar
1. Abra `Configurar Conexao`.
2. Selecione `Wireless (TCP)`.
3. Preencha `Host` e `Porta` do dispositivo/servidor.
4. Clique em `Conectar` para testar.
5. Clique em `Salvar` para gravar a ultima conexao usada.

## Configuracoes salvas
No arquivo do projeto (secao `COMMUNICATION`):
- `type`: `serial` ou `wireless`
- `host`: IP ou hostname do dispositivo
- `net_port`: porta TCP do dispositivo
- `auto_connect`: conecta automaticamente ao abrir o projeto

Ao abrir o projeto, o app tenta usar a ultima conexao salva.

## Observacoes
- O protocolo e identico ao da serial, apenas o transporte muda para TCP.
- O console (CMD) mostra os dados enviados/recebidos, exceto o stream do dash,
  para nao poluir a tela.
