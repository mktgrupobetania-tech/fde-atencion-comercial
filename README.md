# fde-atencion-comercial

Motor LLM base (Preentrega 2): recibe la consulta de un cliente de un comercio de cotillón y devuelve
intención, respuesta sugerida y propuesta de registro, validadas con Pydantic, con tokens, costo y latencia.
Las consultas de prueba son sintéticas.

## Cómo correrlo (clon limpio, Python 3.10+)

```bash
python -m venv .venv
.venv\Scripts\activate          # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # completar ANTHROPIC_API_KEY
python src/motor.py             # una consulta
python src/motor.py --medir     # 5 consultas + promedios
python src/motor.py --error     # ejecuciones con error
```

## Estructura

- `src/motor.py`: llamada al modelo, medición, reintento y errores
- `src/contrato.py`: `Entrada` y `Salida`
- `src/prompt.py`: plantillas del prompt
