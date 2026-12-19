"""Funções pequenas usadas em todo o programa."""
import re
import unicodedata


def normalizar_codigo(valor) -> str:
    """Código de barras como texto, sem espaços, sem '.0' e sem zeros à esquerda.

    O sistema da empresa não lê zeros à esquerda, e o PDF de retorno também
    vem sem eles, então tudo é comparado nesse formato.
    """
    if valor is None:
        return ""
    if isinstance(valor, float):
        valor = int(valor) if valor.is_integer() else valor
    texto = str(valor).strip().replace(" ", "")
    if texto.endswith(".0"):
        texto = texto[:-2]
    return texto.lstrip("0")


def normalizar_texto(texto) -> str:
    """Minúsculas, sem acentos e sem espaços extras (para comparar cabeçalhos)."""
    if texto is None:
        return ""
    texto = unicodedata.normalize("NFKD", str(texto))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    # Arquivos com encoding quebrado trazem '�' no lugar do acento
    texto = texto.replace("�", "")
    return " ".join(texto.lower().split())


def apenas_digitos(texto) -> str:
    return re.sub(r"\D", "", str(texto or ""))


def validar_cnpj(cnpj) -> bool:
    d = apenas_digitos(cnpj)
    if len(d) != 14 or d == d[0] * 14:
        return False

    def digito(base: str, pesos: list[int]) -> str:
        resto = sum(int(n) * p for n, p in zip(base, pesos)) % 11
        return "0" if resto < 2 else str(11 - resto)

    pesos1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    pesos2 = [6] + pesos1
    return d[12] == digito(d[:12], pesos1) and d[13] == digito(d[:13], pesos2)


def formatar_cnpj(cnpj) -> str:
    d = apenas_digitos(cnpj)
    if len(d) != 14:
        return str(cnpj or "").strip()
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"


def converter_numero(texto) -> float:
    """Converte '7,432.95', '7.432,95', '8.19' ou '8,19' para float."""
    s = str(texto).strip().replace("R$", "").replace("$", "").replace(" ", "")
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        inteiro, _, decimal = s.rpartition(",")
        s = f"{inteiro.replace(',', '')}.{decimal}" if len(decimal) != 3 else s.replace(",", "")
    return float(s)


def nome_arquivo_seguro(texto: str) -> str:
    return re.sub(r'[\\/:*?"<>|]+', "-", texto).strip()
