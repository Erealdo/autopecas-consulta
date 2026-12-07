"""
Define (ou troca) a senha do gerente.

A senha NÃO é gravada. O arquivo senha_gerente.json guarda apenas um "sal"
aleatório e o hash PBKDF2-SHA256 da senha. Para conferir, o servidor calcula
o hash do que foi digitado e compara os dois.

Senha inicial do projeto: gerente123 (troque rodando este arquivo).
"""
import getpass
import hashlib
import json
import secrets
from pathlib import Path

ARQUIVO_SENHA = Path(__file__).resolve().parent / "senha_gerente.json"
ITERACOES = 200_000


def gerar_registro(senha):
    salt = secrets.token_bytes(16)
    hash_ = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), salt, ITERACOES)
    return {"algoritmo": "pbkdf2_sha256", "iteracoes": ITERACOES,
            "salt": salt.hex(), "hash": hash_.hex()}


def main():
    senha = getpass.getpass("Nova senha do gerente (mínimo 6 caracteres): ")
    if len(senha) < 6:
        print("Senha muito curta. Nada foi alterado.")
        return
    if getpass.getpass("Repita a senha: ") != senha:
        print("As senhas não conferem. Nada foi alterado.")
        return
    ARQUIVO_SENHA.write_text(json.dumps(gerar_registro(senha), indent=2), encoding="utf-8")
    print(f"Senha do gerente atualizada em {ARQUIVO_SENHA.name}.")


if __name__ == "__main__":
    main()
