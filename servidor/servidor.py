"""
SERVIDOR - Sistema de Consulta AutoPeças (Projeto Integrador III-A)

Responsabilidades:
  - Armazenar as informações (arquivos JSON na pasta "dados")
  - Receber as solicitações do cliente pela rede (socket TCP)
  - Processar cada solicitação e devolver a resposta
  - Proteger a comunicação com TLS (biblioteca padrão "ssl" do Python)
  - Não expor dados sensíveis (preço de custo, dados pessoais do cliente, valores)
  - Exigir senha do gerente para cadastrar e atualizar informações
"""
import datetime
import hashlib
import hmac
import json
import logging
import os
import re
import socket
import ssl
import threading
import time
from pathlib import Path

# ----------------------------- Configuração -----------------------------
HOST = "127.0.0.1"   # troque para "0.0.0.0" se quiser aceitar outras máquinas da rede
PORTA = 5050
TAMANHO_MAXIMO = 4096  # bytes por solicitação (evita requisições abusivas)

BASE = Path(__file__).resolve().parent.parent
PASTA_DADOS = BASE / "servidor" / "dados"
PASTA_CERTS = BASE / "certificados"
PASTA_LOGS = BASE / "logs"
ARQUIVO_SENHA = BASE / "seguranca" / "senha_gerente.json"

MAX_TENTATIVAS = 3        # erros de senha seguidos antes do bloqueio
TEMPO_BLOQUEIO = 60       # segundos de bloqueio

STATUS_VALIDOS = [
    "Aguardando avaliação",
    "Aguardando aprovação do orçamento",
    "Aguardando peça",
    "Em manutenção",
    "Pronto para retirada",
    "Entregue",
]

PASTA_LOGS.mkdir(exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%d/%m/%Y %H:%M:%S",
    handlers=[
        logging.FileHandler(PASTA_LOGS / "servidor.log", encoding="utf-8"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger("servidor")


# ------------------------------- Dados ----------------------------------
def carregar(nome_arquivo):
    """Lê o arquivo JSON a cada consulta (assim, alterações aparecem na hora)."""
    with open(PASTA_DADOS / nome_arquivo, encoding="utf-8") as arquivo:
        return json.load(arquivo)


TRAVA_ARQUIVOS = threading.Lock()  # evita que duas gravações aconteçam ao mesmo tempo


def salvar(nome_arquivo, dados):
    """Grava em um arquivo temporário e depois substitui (não corrompe o JSON se algo falhar)."""
    destino = PASTA_DADOS / nome_arquivo
    temporario = destino.with_suffix(".tmp")
    with open(temporario, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=2)
    os.replace(temporario, destino)


def normalizar_placa(placa):
    return re.sub(r"[\s-]", "", placa).upper()


# ----------------------------- Validações --------------------------------
class DadoInvalido(Exception):
    pass


def texto(dados, campo, minimo, maximo, rotulo):
    valor = str(dados.get(campo, "")).strip()
    if not minimo <= len(valor) <= maximo:
        raise DadoInvalido(f"{rotulo}: informe de {minimo} a {maximo} caracteres.")
    return valor


def numero(dados, campo, rotulo, inteiro=False):
    try:
        valor = int(dados[campo]) if inteiro else round(float(dados[campo]), 2)
    except (KeyError, TypeError, ValueError):
        raise DadoInvalido(f"{rotulo}: valor numérico inválido.")
    if valor < 0:
        raise DadoInvalido(f"{rotulo}: não pode ser negativo.")
    return valor


def validar_codigo(codigo):
    codigo = str(codigo).strip().upper()
    if not re.fullmatch(r"[A-Z0-9-]{1,20}", codigo):
        raise DadoInvalido("Código inválido. Exemplo de formato: PC-1001")
    return codigo


def validar_placa(placa):
    placa = normalizar_placa(str(placa))
    # Aceita placa antiga (ABC1234) e Mercosul (ABC1D23)
    if not re.fullmatch(r"[A-Z]{3}[0-9][A-Z0-9][0-9]{2}", placa):
        raise DadoInvalido("Placa inválida. Use o formato ABC1234 ou ABC1D23.")
    return placa


def peca_publica(peca):
    """Somente campos públicos: o preço de custo NÃO é enviado."""
    return {campo: peca[campo] for campo in
            ("codigo", "nome", "categoria", "marca", "preco_venda", "estoque", "localizacao")}


def os_publica(os_):
    """Nome, telefone e valor do cliente NÃO são enviados."""
    return {campo: os_[campo] for campo in
            ("numero_os", "placa", "veiculo", "servico", "status", "data_entrada", "previsao_entrega")}


# ------------------------- Regras de cada consulta -----------------------
def consultar_peca(dados):
    codigo = validar_codigo(dados.get("codigo", ""))
    for peca in carregar("pecas.json"):
        if peca["codigo"] == codigo:
            return {"ok": True, "peca": peca_publica(peca)}
    return {"ok": False, "erro": f"Nenhuma peça encontrada com o código {codigo}."}


def pecas_compativeis(dados):
    modelo = texto(dados, "modelo", 2, 40, "Modelo")
    busca = modelo.lower()
    resultado = []
    modelos_encontrados = set()
    for peca in carregar("pecas.json"):
        compativeis = [m for m in peca["modelos"] if busca in m.lower()]
        if compativeis:
            modelos_encontrados.update(compativeis)
            resultado.append(peca_publica(peca))

    if not resultado:
        return {"ok": False, "erro": f"Nenhuma peça compatível com '{modelo}'."}
    return {"ok": True, "modelos": sorted(modelos_encontrados), "pecas": resultado}


def status_os(dados):
    placa = validar_placa(dados.get("placa", ""))
    ordens = [os_publica(o) for o in carregar("ordens_servico.json") if o["placa"] == placa]
    if not ordens:
        return {"ok": False, "erro": f"Nenhuma ordem de serviço encontrada para a placa {placa}."}
    return {"ok": True, "ordens": ordens}


# ------------------- Cadastros e atualizações (gerente) -------------------
def login(dados):
    return {"ok": True}


def cadastrar_peca(dados):
    modelos = [str(m).strip() for m in dados.get("modelos", []) if str(m).strip()]
    if not modelos or any(not 2 <= len(m) <= 40 for m in modelos):
        raise DadoInvalido("Informe pelo menos um modelo compatível (2 a 40 caracteres cada).")
    nova = {
        "codigo": validar_codigo(dados.get("codigo", "")),
        "nome": texto(dados, "nome", 2, 60, "Nome"),
        "categoria": texto(dados, "categoria", 2, 30, "Categoria"),
        "marca": texto(dados, "marca", 1, 30, "Marca"),
        "preco_venda": numero(dados, "preco_venda", "Preço de venda"),
        "preco_custo": numero(dados, "preco_custo", "Preço de custo"),
        "estoque": numero(dados, "estoque", "Estoque", inteiro=True),
        "localizacao": texto(dados, "localizacao", 1, 40, "Localização"),
        "modelos": modelos,
    }
    with TRAVA_ARQUIVOS:
        pecas = carregar("pecas.json")
        if any(p["codigo"] == nova["codigo"] for p in pecas):
            raise DadoInvalido(f"Já existe uma peça com o código {nova['codigo']}.")
        pecas.append(nova)
        salvar("pecas.json", pecas)
    return {"ok": True, "mensagem": f"Peça {nova['codigo']} cadastrada.", "peca": peca_publica(nova)}


def atualizar_peca(dados):
    codigo = validar_codigo(dados.get("codigo", ""))
    alteracoes = {}
    if "preco_venda" in dados:
        alteracoes["preco_venda"] = numero(dados, "preco_venda", "Preço de venda")
    if "estoque" in dados:
        alteracoes["estoque"] = numero(dados, "estoque", "Estoque", inteiro=True)
    if "localizacao" in dados:
        alteracoes["localizacao"] = texto(dados, "localizacao", 1, 40, "Localização")
    if not alteracoes:
        raise DadoInvalido("Nenhuma alteração informada.")

    with TRAVA_ARQUIVOS:
        pecas = carregar("pecas.json")
        for peca in pecas:
            if peca["codigo"] == codigo:
                peca.update(alteracoes)
                salvar("pecas.json", pecas)
                return {"ok": True, "mensagem": f"Peça {codigo} atualizada.", "peca": peca_publica(peca)}
    return {"ok": False, "erro": f"Nenhuma peça encontrada com o código {codigo}."}


def cadastrar_os(dados):
    nova = {
        "numero_os": "",
        "placa": validar_placa(dados.get("placa", "")),
        "veiculo": texto(dados, "veiculo", 2, 40, "Veículo"),
        "servico": texto(dados, "servico", 2, 80, "Serviço"),
        "status": STATUS_VALIDOS[0],
        "data_entrada": datetime.date.today().strftime("%d/%m/%Y"),
        "previsao_entrega": str(dados.get("previsao_entrega", "")).strip()[:20] or "A definir",
        "cliente_nome": texto(dados, "cliente_nome", 2, 60, "Nome do cliente"),
        "cliente_telefone": str(dados.get("cliente_telefone", "")).strip()[:20],
        "valor_total": numero(dados, "valor_total", "Valor total") if dados.get("valor_total") not in (None, "") else 0.0,
    }
    with TRAVA_ARQUIVOS:
        ordens = carregar("ordens_servico.json")
        ano = datetime.date.today().year
        do_ano = [int(o["numero_os"].split("-")[-1]) for o in ordens if o["numero_os"].startswith(f"OS-{ano}-")]
        nova["numero_os"] = f"OS-{ano}-{max(do_ano, default=0) + 1:04d}"
        ordens.append(nova)
        salvar("ordens_servico.json", ordens)
    return {"ok": True, "mensagem": f"Ordem de serviço {nova['numero_os']} aberta.", "ordens": [os_publica(nova)]}


def atualizar_os(dados):
    numero_os = str(dados.get("numero_os", "")).strip().upper()
    status = str(dados.get("status", "")).strip()
    if status not in STATUS_VALIDOS:
        raise DadoInvalido("Status inválido.")
    previsao = str(dados.get("previsao_entrega", "")).strip()[:20]

    with TRAVA_ARQUIVOS:
        ordens = carregar("ordens_servico.json")
        for os_ in ordens:
            if os_["numero_os"] == numero_os:
                os_["status"] = status
                if previsao:
                    os_["previsao_entrega"] = previsao
                salvar("ordens_servico.json", ordens)
                return {"ok": True, "mensagem": f"{numero_os} atualizada para '{status}'.", "ordens": [os_publica(os_)]}
    return {"ok": False, "erro": f"Ordem de serviço {numero_os} não encontrada."}


ACOES = {
    "ping": lambda dados: {"ok": True},
    "consultar_peca": consultar_peca,
    "pecas_compativeis": pecas_compativeis,
    "status_os": status_os,
}

# Ações que alteram dados: exigem a senha do gerente
ACOES_GERENTE = {
    "login": login,
    "cadastrar_peca": cadastrar_peca,
    "atualizar_peca": atualizar_peca,
    "cadastrar_os": cadastrar_os,
    "atualizar_os": atualizar_os,
}


# ---------------------------- Autenticação --------------------------------
TENTATIVAS = {}  # ip -> (erros seguidos, bloqueado até)


def senha_correta(senha):
    """Compara o hash PBKDF2 da senha digitada com o hash salvo (a senha não fica gravada)."""
    with open(ARQUIVO_SENHA, encoding="utf-8") as arquivo:
        cfg = json.load(arquivo)
    calculado = hashlib.pbkdf2_hmac("sha256", str(senha).encode("utf-8"),
                                    bytes.fromhex(cfg["salt"]), cfg["iteracoes"])
    return hmac.compare_digest(calculado.hex(), cfg["hash"])


def autenticar(ip, senha):
    """Devolve None se a senha estiver correta, ou a mensagem de erro."""
    erros, bloqueado_ate = TENTATIVAS.get(ip, (0, 0))
    if time.time() < bloqueado_ate:
        return f"Acesso bloqueado. Aguarde {int(bloqueado_ate - time.time())} segundos."
    if senha_correta(senha):
        TENTATIVAS.pop(ip, None)
        return None
    erros += 1
    if erros >= MAX_TENTATIVAS:
        TENTATIVAS[ip] = (0, time.time() + TEMPO_BLOQUEIO)
        log.warning(f"{ip} | {MAX_TENTATIVAS} senhas erradas seguidas: bloqueado por {TEMPO_BLOQUEIO} s")
        return f"Senha incorreta. Acesso bloqueado por {TEMPO_BLOQUEIO} segundos."
    TENTATIVAS[ip] = (erros, 0)
    return "Senha incorreta."


def processar(solicitacao, ip):
    acao = solicitacao.get("acao")
    if acao in ACOES:
        funcao = ACOES[acao]
    elif acao in ACOES_GERENTE:
        erro = autenticar(ip, solicitacao.get("senha", ""))
        if erro:
            return {"ok": False, "erro": erro, "auth": False}
        funcao = ACOES_GERENTE[acao]
    else:
        return {"ok": False, "erro": "Ação desconhecida."}
    try:
        return funcao(solicitacao)
    except DadoInvalido as erro:
        return {"ok": False, "erro": str(erro)}


# ---------------------------- Comunicação --------------------------------
def receber_mensagem(conexao):
    buffer = b""
    while not buffer.endswith(b"\n"):
        parte = conexao.recv(1024)
        if not parte:
            break
        buffer += parte
        if len(buffer) > TAMANHO_MAXIMO:
            raise ValueError("Solicitação maior que o permitido")
    return buffer.decode("utf-8").strip()


def atender_cliente(conexao_tcp, endereco, contexto_tls):
    ip = f"{endereco[0]}:{endereco[1]}"
    try:
        conexao_tcp.settimeout(10)
        with contexto_tls.wrap_socket(conexao_tcp, server_side=True) as conexao:
            log.info(f"Conexão segura com {ip} | {conexao.version()} | {conexao.cipher()[0]}")
            recebido = receber_mensagem(conexao)
            try:
                solicitacao = json.loads(recebido)
                acao = solicitacao.get("acao")
                resposta = processar(solicitacao, endereco[0])
            except (json.JSONDecodeError, AttributeError):
                acao = "invalida"
                resposta = {"ok": False, "erro": "Solicitação em formato inválido."}

            tipo = " (gerente)" if acao in ACOES_GERENTE else ""
            detalhe = f" | {resposta['mensagem']}" if resposta.get("mensagem") else ""
            log.info(f"{ip} | ação: {acao}{tipo} | sucesso: {resposta['ok']}{detalhe}")
            conexao.sendall((json.dumps(resposta, ensure_ascii=False) + "\n").encode("utf-8"))
    except ssl.SSLError as erro:
        log.warning(f"{ip} | conexão recusada: falha no TLS ({erro.reason})")
    except Exception as erro:
        log.error(f"{ip} | erro: {erro}")


def iniciar():
    arquivo_crt = PASTA_CERTS / "servidor.crt"
    arquivo_key = PASTA_CERTS / "servidor.key"
    if not (arquivo_crt.exists() and arquivo_key.exists()):
        print("Certificado não encontrado. Rode primeiro: 1_gerar_certificado")
        return

    contexto_tls = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    contexto_tls.minimum_version = ssl.TLSVersion.TLSv1_2
    contexto_tls.load_cert_chain(certfile=arquivo_crt, keyfile=arquivo_key)

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as servidor:
        servidor.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        servidor.bind((HOST, PORTA))
        servidor.listen()
        servidor.settimeout(1.0)  # permite encerrar com Ctrl+C no Windows

        print("=" * 60)
        print("  SERVIDOR AUTOPEÇAS - CONSULTA DE INFORMAÇÕES")
        print(f"  Escutando em {HOST}:{PORTA} com TLS (mínimo TLS 1.2)")
        print("  Pressione Ctrl+C para encerrar")
        print("=" * 60)

        try:
            while True:
                try:
                    conexao, endereco = servidor.accept()
                except socket.timeout:
                    continue
                threading.Thread(
                    target=atender_cliente,
                    args=(conexao, endereco, contexto_tls),
                    daemon=True,
                ).start()
        except KeyboardInterrupt:
            log.info("Servidor encerrado pelo usuário.")


if __name__ == "__main__":
    iniciar()
