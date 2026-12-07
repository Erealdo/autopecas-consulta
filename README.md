# Sistema de Consulta AutoPeças – Projeto Integrador III-A

Aplicação cliente-servidor, em linha de comando, para uma empresa de autopeças e oficina de veículos pesados. Ela permite:

1. Consultar uma peça pelo código (preço, estoque e localização na loja)
2. Listar as peças compatíveis com um modelo de caminhão
3. Consultar o status da ordem de serviço da oficina pela placa

Na **área do gerente**, protegida por senha, também é possível:

4. Cadastrar uma nova peça
5. Atualizar o preço, o estoque ou a localização de uma peça
6. Abrir uma nova ordem de serviço
7. Atualizar o status de uma ordem de serviço

**Senha inicial do gerente: `gerente123`**. Para trocá-la, use `trocar_senha_gerente.bat`.

## Segurança

- **Comunicação criptografada com TLS** (biblioteca padrão `ssl` do Python, versão mínima TLS 1.2). O certificado é gerado com a biblioteca `cryptography`.
- **O cliente verifica o certificado do servidor** antes de enviar qualquer dado. Se o servidor não for o esperado, a conexão é cancelada.
- **Conexões sem criptografia são recusadas** pelo servidor e registradas no log.
- **Não há exposição de dados sensíveis.** O servidor guarda o preço de custo, o nome e o telefone do cliente e o valor da OS, mas **nunca os envia** nas respostas.
- **As entradas são validadas** (formato do código, da placa e do modelo) e há limite de tamanho por solicitação.
- **A área do gerente exige senha.** A senha não é gravada: o servidor guarda só o hash PBKDF2-SHA256 com sal aleatório. Depois de 3 senhas erradas seguidas, o acesso fica bloqueado por 60 segundos.
- **Gravação segura dos arquivos:** cada alteração é gravada num arquivo temporário que depois substitui o original, com uma trava contra gravações simultâneas.
- **Log de acessos e alterações** em `logs/servidor.log`.

## Estrutura

```
autopecas-consulta/
├── 0_instalar_dependencias.bat   # instala a biblioteca cryptography
├── 1_gerar_certificado.bat       # cria o certificado TLS
├── 2_iniciar_servidor.bat        # sobe o servidor
├── 3_iniciar_cliente.bat         # abre o menu de consultas
├── trocar_senha_gerente.bat      # define uma nova senha do gerente
├── README.md
├── requirements.txt
├── certificados/                 # servidor.crt e servidor.key (gerados)
├── cliente/
│   └── cliente.py                # menu, envio das consultas e exibição
├── servidor/
│   ├── servidor.py               # recebe, processa e responde
│   └── dados/
│       ├── pecas.json            # catálogo de peças e acessórios
│       └── ordens_servico.json   # ordens de serviço da oficina
├── seguranca/
│   ├── gerar_certificado.py
│   ├── definir_senha.py
│   └── senha_gerente.json        # hash da senha (não a senha em si)
└── logs/                         # servidor.log (criado ao rodar)
```

## Como executar

Requisito: Python 3.10 ou mais recente.

**Windows** (dois cliques em cada arquivo, nesta ordem):

1. `0_instalar_dependencias.bat` (só na primeira vez)
2. `1_gerar_certificado.bat` (só na primeira vez)
3. `2_iniciar_servidor.bat` (deixe a janela aberta)
4. `3_iniciar_cliente.bat` (abre em outra janela)

**Linux/macOS** (no terminal, dentro da pasta do projeto):

```
python3 -m pip install -r requirements.txt
python3 seguranca/gerar_certificado.py
python3 servidor/servidor.py        # terminal 1
python3 cliente/cliente.py          # terminal 2
```

## Dados para teste

| Consulta        | Exemplos                                |
|-----------------|-----------------------------------------|
| Código de peça  | PC-1001, PC-2002 (sem estoque), AC-5003 |
| Modelo          | FH, R440, Scania, Actros, DAF           |
| Placa           | RTA4B21, QWE7C45, GHI2D88, BRA3E19      |

Os dados ficam em `servidor/dados/`. Como o servidor lê os arquivos a cada consulta, uma alteração feita no JSON aparece na hora, sem precisar reiniciá-lo.
