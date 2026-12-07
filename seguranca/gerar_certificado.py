"""
Gera o certificado digital (autoassinado) usado na comunicação TLS
entre o cliente e o servidor.

Arquivos criados na pasta "certificados":
  - servidor.key  -> chave privada (fica SOMENTE no servidor, nunca compartilhar)
  - servidor.crt  -> certificado público (o cliente usa para confiar no servidor)
"""
import datetime
import ipaddress
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

PASTA_CERTS = Path(__file__).resolve().parent.parent / "certificados"
VALIDADE_DIAS = 365


def gerar():
    PASTA_CERTS.mkdir(exist_ok=True)

    print("Gerando chave privada RSA de 2048 bits...")
    chave = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    nome = x509.Name([
        x509.NameAttribute(NameOID.COUNTRY_NAME, "BR"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "AutoPecas - Projeto Integrador"),
        x509.NameAttribute(NameOID.COMMON_NAME, "localhost"),
    ])

    agora = datetime.datetime.now(datetime.timezone.utc)
    certificado = (
        x509.CertificateBuilder()
        .subject_name(nome)
        .issuer_name(nome)
        .public_key(chave.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(agora)
        .not_valid_after(agora + datetime.timedelta(days=VALIDADE_DIAS))
        .add_extension(
            x509.SubjectAlternativeName([
                x509.DNSName("localhost"),
                x509.IPAddress(ipaddress.ip_address("127.0.0.1")),
            ]),
            critical=False,
        )
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(chave, hashes.SHA256())
    )

    (PASTA_CERTS / "servidor.key").write_bytes(
        chave.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    (PASTA_CERTS / "servidor.crt").write_bytes(
        certificado.public_bytes(serialization.Encoding.PEM)
    )

    print(f"Certificado criado em: {PASTA_CERTS}")
    print(f"  - servidor.crt (válido por {VALIDADE_DIAS} dias)")
    print("  - servidor.key (chave privada - NÃO compartilhe)")


if __name__ == "__main__":
    gerar()
