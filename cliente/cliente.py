"""
CLIENTE - Sistema de Consulta AutoPeças (Projeto Integrador III-A)

Responsabilidades:
  - Permitir que o usuário faça consultas pelo menu
  - Enviar as solicitações ao servidor pela rede, com TLS
  - Verificar o certificado do servidor antes de enviar qualquer dado
  - Apresentar as respostas de forma organizada
  - Área do gerente (com senha) para cadastrar e atualizar informações
"""
import getpass
import json
import socket
import ssl
from pathlib import Path

HOST = "127.0.0.1"
PORTA = 5050
NOME_SERVIDOR = "localhost"  # precisa bater com o nome gravado no certificado

BASE = Path(__file__).resolve().parent.parent
CERTIFICADO_SERVIDOR = BASE / "certificados" / "servidor.crt"

STATUS_OS = [
    "Aguardando avaliação",
    "Aguardando aprovação do orçamento",
    "Aguardando peça",
    "Em manutenção",
    "Pronto para retirada",
    "Entregue",
]

senha_gerente = None  # guardada só na memória enquanto o programa está aberto


# ---------------------------- Comunicação --------------------------------
def criar_contexto_tls():
    contexto = ssl.create_default_context(ssl.Purpose.SERVER_AUTH, cafile=CERTIFICADO_SERVIDOR)
    contexto.minimum_version = ssl.TLSVersion.TLSv1_2
    return contexto


def enviar(solicitacao, mostrar_conexao=False):
    """Abre uma conexão segura, envia a solicitação e devolve a resposta."""
    contexto = criar_contexto_tls()
    with socket.create_connection((HOST, PORTA), timeout=5) as tcp:
        with contexto.wrap_socket(tcp, server_hostname=NOME_SERVIDOR) as conexao:
            if mostrar_conexao:
                print(f"  Conexão segura estabelecida: {conexao.version()} | {conexao.cipher()[0]}")
                print(f"  Certificado do servidor verificado: {NOME_SERVIDOR}")
            conexao.sendall((json.dumps(solicitacao) + "\n").encode("utf-8"))

            buffer = b""
            while not buffer.endswith(b"\n"):
                parte = conexao.recv(4096)
                if not parte:
                    break
                buffer += parte
    return json.loads(buffer.decode("utf-8"))


# ---------------------------- Apresentação -------------------------------
def moeda(valor):
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def situacao_estoque(qtd):
    if qtd == 0:
        return "SEM ESTOQUE"
    if qtd <= 2:
        return f"{qtd} un. (estoque baixo)"
    return f"{qtd} un."


def linha():
    print("-" * 70)


def mostrar_peca(p):
    linha()
    print(f"  Código......: {p['codigo']}")
    print(f"  Peça........: {p['nome']}")
    print(f"  Categoria...: {p['categoria']}")
    print(f"  Marca.......: {p['marca']}")
    print(f"  Preço.......: {moeda(p['preco_venda'])}")
    print(f"  Estoque.....: {situacao_estoque(p['estoque'])}")
    print(f"  Localização.: {p['localizacao']}")
    linha()


def mostrar_compativeis(resposta):
    linha()
    print(f"  Modelos encontrados: {', '.join(resposta['modelos'])}")
    linha()
    print(f"  {'CÓDIGO':<9}{'PEÇA':<40}{'PREÇO':>13}  ESTOQUE")
    for p in resposta["pecas"]:
        nome = p["nome"] if len(p["nome"]) <= 38 else p["nome"][:35] + "..."
        print(f"  {p['codigo']:<9}{nome:<40}{moeda(p['preco_venda']):>13}  {situacao_estoque(p['estoque'])}")
    linha()
    print(f"  Total: {len(resposta['pecas'])} peça(s)")


def mostrar_ordens(resposta):
    for os_ in resposta["ordens"]:
        linha()
        print(f"  Ordem de serviço..: {os_['numero_os']}")
        print(f"  Placa / Veículo...: {os_['placa']} - {os_['veiculo']}")
        print(f"  Serviço...........: {os_['servico']}")
        print(f"  Data de entrada...: {os_['data_entrada']}")
        print(f"  STATUS............: >>> {os_['status'].upper()} <<<")
        print(f"  Previsão entrega..: {os_['previsao_entrega']}")
    linha()


# -------------------------- Envio e tratamento ---------------------------
def executar(solicitacao, exibir=None):
    """Envia ao servidor, trata erros de rede e mostra a resposta. Devolve a resposta (ou None)."""
    global senha_gerente
    try:
        resposta = enviar(solicitacao)
    except ConnectionRefusedError:
        print("\n  [ERRO] Servidor não está rodando. Inicie com 2_iniciar_servidor.")
        return None
    except ssl.SSLCertVerificationError:
        print("\n  [ERRO] Certificado do servidor não é confiável. Conexão cancelada.")
        return None
    except (socket.timeout, OSError) as erro:
        print(f"\n  [ERRO] Falha na comunicação com o servidor: {erro}")
        return None

    print()
    if resposta.get("ok"):
        if resposta.get("mensagem"):
            print(f"  [OK] {resposta['mensagem']}")
        if exibir:
            exibir(resposta)
        return resposta
    if resposta.get("auth") is False:
        senha_gerente = None  # pede a senha de novo na próxima vez
    print(f"  [AVISO] {resposta.get('erro')}")
    return None


def perguntar(rotulo, obrigatorio=True):
    while True:
        valor = input(f"  {rotulo}: ").strip()
        if valor or not obrigatorio:
            return valor
        print("  Campo obrigatório.")


def perguntar_numero(rotulo, inteiro=False, obrigatorio=True):
    while True:
        valor = input(f"  {rotulo}: ").strip().replace("R$", "").strip()
        if not valor and not obrigatorio:
            return None
        try:
            if inteiro:
                return int(valor)
            # aceita 1.890,50 ou 1890.50
            if "," in valor:
                valor = valor.replace(".", "").replace(",", ".")
            return float(valor)
        except ValueError:
            print("  Digite um número válido.")


def entrar_como_gerente():
    """Pede a senha uma vez e confirma com o servidor."""
    global senha_gerente
    if senha_gerente:
        return True
    print("\n  --- ÁREA DO GERENTE ---")
    senha = input("  Senha do gerente: ")
    if executar({"acao": "login", "senha": senha}) is None:
        return False
    senha_gerente = senha
    print("  [OK] Acesso de gerente liberado.")
    return True


# ------------------------- Cadastros e atualizações -----------------------
def cadastrar_peca():
    print("\n  --- CADASTRAR NOVA PEÇA ---")
    dados = {
        "acao": "cadastrar_peca",
        "senha": senha_gerente,
        "codigo": perguntar("Código (ex.: PC-1003)").upper(),
        "nome": perguntar("Nome da peça"),
        "categoria": perguntar("Categoria (ex.: Freios, Filtros, Acessórios)"),
        "marca": perguntar("Marca"),
        "preco_venda": perguntar_numero("Preço de venda (R$)"),
        "preco_custo": perguntar_numero("Preço de custo (R$) - não aparece nas consultas"),
        "estoque": perguntar_numero("Quantidade em estoque", inteiro=True),
        "localizacao": perguntar("Localização na loja"),
        "modelos": [m.strip() for m in perguntar("Modelos compatíveis (separe por vírgula)").split(",")],
    }
    executar(dados, lambda r: mostrar_peca(r["peca"]))


def atualizar_peca():
    print("\n  --- ATUALIZAR PEÇA ---")
    codigo = perguntar("Código da peça").upper()
    atual = executar({"acao": "consultar_peca", "codigo": codigo}, lambda r: mostrar_peca(r["peca"]))
    if not atual:
        return
    print("  Deixe em branco o que não quiser alterar.")
    dados = {"acao": "atualizar_peca", "senha": senha_gerente, "codigo": codigo}
    preco = perguntar_numero("Novo preço de venda (R$)", obrigatorio=False)
    estoque = perguntar_numero("Nova quantidade em estoque", inteiro=True, obrigatorio=False)
    local = perguntar("Nova localização", obrigatorio=False)
    if preco is not None:
        dados["preco_venda"] = preco
    if estoque is not None:
        dados["estoque"] = estoque
    if local:
        dados["localizacao"] = local
    if len(dados) == 3:
        print("  Nenhuma alteração feita.")
        return
    executar(dados, lambda r: mostrar_peca(r["peca"]))


def cadastrar_os():
    print("\n  --- ABRIR NOVA ORDEM DE SERVIÇO ---")
    dados = {
        "acao": "cadastrar_os",
        "senha": senha_gerente,
        "placa": perguntar("Placa do veículo"),
        "veiculo": perguntar("Veículo (marca e modelo)"),
        "servico": perguntar("Serviço a realizar"),
        "previsao_entrega": perguntar("Previsão de entrega (dd/mm/aaaa ou em branco)", obrigatorio=False),
        "cliente_nome": perguntar("Nome do cliente - não aparece nas consultas"),
        "cliente_telefone": perguntar("Telefone do cliente - não aparece nas consultas", obrigatorio=False),
        "valor_total": perguntar_numero("Valor do orçamento (R$, ou em branco)", obrigatorio=False),
    }
    executar(dados, mostrar_ordens)


def atualizar_os():
    print("\n  --- ATUALIZAR STATUS DA ORDEM DE SERVIÇO ---")
    placa = perguntar("Placa do veículo")
    resposta = executar({"acao": "status_os", "placa": placa}, mostrar_ordens)
    if not resposta:
        return
    ordens = resposta["ordens"]
    if len(ordens) == 1:
        numero_os = ordens[0]["numero_os"]
    else:
        numero_os = perguntar("Número da OS que deseja atualizar").upper()

    print("  Novo status:")
    for i, status in enumerate(STATUS_OS, start=1):
        print(f"    {i} - {status}")
    escolha = perguntar_numero("Escolha o status", inteiro=True)
    if not 1 <= escolha <= len(STATUS_OS):
        print("  Opção inválida.")
        return
    previsao = perguntar("Nova previsão de entrega (em branco mantém a atual)", obrigatorio=False)
    executar({"acao": "atualizar_os", "senha": senha_gerente, "numero_os": numero_os,
              "status": STATUS_OS[escolha - 1], "previsao_entrega": previsao}, mostrar_ordens)


# -------------------------------- Menu -----------------------------------
def mostrar_menu():
    print()
    print("  CONSULTAS")
    print("  1 - Consultar peça por código")
    print("  2 - Peças compatíveis com um modelo")
    print("  3 - Status da ordem de serviço (pela placa)")
    print()
    print("  ÁREA DO GERENTE (requer senha)")
    print("  4 - Cadastrar nova peça")
    print("  5 - Atualizar preço, estoque ou localização de uma peça")
    print("  6 - Abrir nova ordem de serviço")
    print("  7 - Atualizar status de uma ordem de serviço")
    print()
    print("  0 - Sair")


def main():
    if not CERTIFICADO_SERVIDOR.exists():
        print("Certificado não encontrado. Rode primeiro: 1_gerar_certificado")
        return

    print("=" * 70)
    print("        AUTOPEÇAS LINHA PESADA - SISTEMA DE CONSULTA")
    print("=" * 70)
    try:
        enviar({"acao": "ping"}, mostrar_conexao=True)
    except (ConnectionRefusedError, OSError):
        print("  [ERRO] Servidor não está rodando. Inicie com 2_iniciar_servidor.")
        return

    acoes_gerente = {"4": cadastrar_peca, "5": atualizar_peca, "6": cadastrar_os, "7": atualizar_os}

    while True:
        mostrar_menu()
        opcao = input("\n  Escolha uma opção: ").strip()

        if opcao == "1":
            codigo = input("  Código da peça (ex.: PC-1001): ")
            executar({"acao": "consultar_peca", "codigo": codigo}, lambda r: mostrar_peca(r["peca"]))
        elif opcao == "2":
            modelo = input("  Modelo do veículo (ex.: FH, R440, Actros): ")
            executar({"acao": "pecas_compativeis", "modelo": modelo}, mostrar_compativeis)
        elif opcao == "3":
            placa = input("  Placa do veículo (ex.: RTA4B21): ")
            executar({"acao": "status_os", "placa": placa}, mostrar_ordens)
        elif opcao in acoes_gerente:
            if entrar_como_gerente():
                acoes_gerente[opcao]()
        elif opcao == "0":
            print("\n  Até logo!")
            break
        else:
            print("  Opção inválida.")


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\n  Até logo!")
