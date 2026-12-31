"""Motor LLM base: consulta -> modelo -> salida validada, con tokens, costo y latencia.

Uso:
  python src/motor.py            una consulta de ejemplo
  python src/motor.py --medir    las 5 consultas de prueba y sus promedios
  python src/motor.py --error    ejecuciones con error (entrada inválida y salida cortada)
"""
import json
import statistics
import sys
import time

import anthropic
from dotenv import load_dotenv
from pydantic import ValidationError

from contrato import Entrada, Salida
from prompt import REINTENTO, SISTEMA, USUARIO

MODELO = "claude-haiku-5-5"
PRECIO_ENTRADA = 0.10  # USD por 1M de tokens (prompts de hasta 100K)
PRECIO_SALIDA = 0.50

# consulta, canal e intención esperada (etiquetada a mano antes de ejecutar)
CONSULTAS = [
    ("C-0001", "whatsapp", "Hola! necesito 50 globos dorados y una guirnalda para un cumple el sábado, ¿los puedo pasar a buscar?", "compra"),
    ("C-0002", "instagram", "¿Cuánto me sale un combo de cotillón para un casamiento de 120 personas?", "cotizacion"),
    ("C-0003", "web", "¿Hacen envíos a barrio norte y aceptan transferencia?", "consulta_info"),
    ("C-0004", "whatsapp", "che lo de la otra vez pero mas, para eso que te dije", "no_clara"),
    ("C-0005", "whatsapp", "¿Me pasás una receta de bizcochuelo de chocolate?", "fuera_de_tema"),
]


def llamar_modelo(mensajes: list, max_tokens: int) -> tuple[str, dict]:
    cliente = anthropic.Anthropic(timeout=60.0)  # lee ANTHROPIC_API_KEY del entorno
    r = cliente.messages.create(
        model=MODELO,
        max_tokens=max_tokens,
        system=SISTEMA,
        messages=mensajes,
        output_config={"effort": "low"},
    )
    texto = "".join(b.text for b in r.content if b.type == "text").strip()
    texto = texto.removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    return texto, {"entrada": r.usage.input_tokens, "salida": r.usage.output_tokens}


def campos_fallidos(e: ValidationError) -> list[dict]:
    return [
        {"campo": ".".join(map(str, err["loc"])) or "(respuesta completa)", "motivo": err["msg"]}
        for err in e.errors()
    ]


def motor(datos: dict, max_tokens: int = 2000) -> dict:
    try:
        entrada = Entrada(**datos)
    except ValidationError as e:
        return {"ok": False, "error": "entrada_invalida", "detalle": campos_fallidos(e)}

    mensajes = [{"role": "user", "content": USUARIO.format(
        id_consulta=entrada.id_consulta, canal=entrada.canal.value, consulta=entrada.consulta)}]
    tokens = {"entrada": 0, "salida": 0}
    inicio = time.perf_counter()

    def medicion() -> dict:
        costo = (tokens["entrada"] * PRECIO_ENTRADA + tokens["salida"] * PRECIO_SALIDA) / 1_000_000
        return {"tokens": dict(tokens), "costo_usd": round(costo, 7),
                "latencia_ms": round((time.perf_counter() - inicio) * 1000)}

    for intento in (1, 2):
        try:
            texto, uso = llamar_modelo(mensajes, max_tokens)
        except anthropic.RateLimitError:
            return {"ok": False, "error": "limite_de_uso", **medicion()}
        except anthropic.APIConnectionError:
            return {"ok": False, "error": "sin_conexion", **medicion()}
        except anthropic.APIStatusError as e:
            return {"ok": False, "error": "error_api", "status": e.status_code, **medicion()}
        except (anthropic.AnthropicError, TypeError) as e:  # p. ej. falta la clave
            return {"ok": False, "error": "configuracion", "detalle": str(e)[:200]}

        tokens["entrada"] += uso["entrada"]
        tokens["salida"] += uso["salida"]
        try:
            salida = Salida.model_validate_json(texto)
            return {"ok": True, "intentos": intento, "salida": salida.model_dump(mode="json"), **medicion()}
        except ValidationError as e:
            fallos = campos_fallidos(e)
            print(f"[intento {intento}] salida inválida: {json.dumps(fallos, ensure_ascii=False)}", file=sys.stderr)
            errores = "; ".join(f"{f['campo']}: {f['motivo']}" for f in fallos)
            mensajes = mensajes[:1] + (
                [{"role": "assistant", "content": texto}] if texto else []
            ) + [{"role": "user", "content": REINTENTO.format(errores=errores)}]

    return {"ok": False, "error": "salida_invalida", "intentos": 2, "detalle": fallos, **medicion()}


def mostrar(resultado: dict) -> None:
    print(json.dumps(resultado, ensure_ascii=False, indent=2))


def medir() -> None:
    filas = []
    for id_consulta, canal, consulta, esperada in CONSULTAS:
        r = motor({"id_consulta": id_consulta, "canal": canal, "consulta": consulta})
        print(f"\n### {id_consulta} ({canal}): {consulta}")
        mostrar(r)
        filas.append((id_consulta, esperada, r))

    print("\n| # | Validó | Intención (esperada / obtenida) | Tokens (ent / sal) | Costo USD | Latencia ms |")
    for i, esperada, r in filas:
        obtenida = r["salida"]["intencion"] if r["ok"] else r["error"]
        t = r.get("tokens", {"entrada": 0, "salida": 0})
        print(f"| {i} | {'sí' if r['ok'] else 'no'} | {esperada} / {obtenida} | {t['entrada']} / {t['salida']} "
              f"| {r.get('costo_usd', 0):.7f} | {r.get('latencia_ms', 0)} |")

    medidas = [r for _, _, r in filas if "tokens" in r]
    if medidas:
        print(f"\nPromedios: entrada {statistics.mean(r['tokens']['entrada'] for r in medidas):.0f} tokens, "
              f"salida {statistics.mean(r['tokens']['salida'] for r in medidas):.0f} tokens, "
              f"costo USD {statistics.mean(r['costo_usd'] for r in medidas):.7f}, "
              f"latencia {statistics.mean(r['latencia_ms'] for r in medidas):.0f} ms")
    aciertos = sum(r["ok"] and r["salida"]["intencion"] == esp for _, esp, r in filas)
    print(f"Exactitud de cualificación (muestra): {aciertos}/{len(filas)} = {100 * aciertos / len(filas):.0f}%")


if __name__ == "__main__":
    load_dotenv()
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    ejemplo = dict(zip(("id_consulta", "canal", "consulta"), CONSULTAS[0][:3]))
    if "--medir" in sys.argv:
        medir()
    elif "--error" in sys.argv:
        print("### Entrada inválida (no llega a llamar a la API)")
        mostrar(motor({"id_consulta": "7", "canal": "telegram", "consulta": "hola"}))
        print("\n### Salida cortada a propósito (max_tokens=30): valida, reintenta y falla", flush=True)
        mostrar(motor(ejemplo, max_tokens=30))

        print("\n### Campos inválidos en la salida (respuesta SIMULADA, sin llamar a la API)", flush=True)
        mala = json.dumps({"intencion": "venta", "nivel_oportunidad": "alta", "resumen": "Pide globos dorados.",
                           "respuesta_sugerida": "Te confirmo el pedido en breve.", "campos_faltantes": [],
                           "fuente": None, "falta_informacion": True, "registrar": True,
                           "requiere_aprobacion": False, "confianza": 1.4})
        globals()["llamar_modelo"] = lambda mensajes, max_tokens: (mala, {"entrada": 0, "salida": 0})
        mostrar(motor(ejemplo))
    else:
        mostrar(motor(ejemplo))
