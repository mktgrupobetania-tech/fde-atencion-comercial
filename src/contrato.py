"""Contrato de datos (historia de usuario H1: operador comercial)."""
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Canal(str, Enum):
    whatsapp = "whatsapp"
    instagram = "instagram"
    web = "web"


class Intencion(str, Enum):
    compra = "compra"
    cotizacion = "cotizacion"
    consulta_info = "consulta_info"
    postventa = "postventa"
    no_clara = "no_clara"
    fuera_de_tema = "fuera_de_tema"


class Nivel(str, Enum):
    alta = "alta"
    media = "media"
    baja = "baja"
    ninguna = "ninguna"


class CampoFaltante(str, Enum):
    producto = "producto"
    cantidad = "cantidad"
    fecha_evento = "fecha_evento"
    zona_entrega = "zona_entrega"
    contacto = "contacto"


class Entrada(BaseModel):
    id_consulta: str = Field(pattern=r"^C-\d{4}$")
    canal: Canal
    consulta: str = Field(min_length=5, max_length=1000)


class Salida(BaseModel):
    model_config = ConfigDict(extra="forbid")

    intencion: Intencion
    nivel_oportunidad: Nivel
    resumen: str = Field(min_length=10, max_length=200)
    respuesta_sugerida: str = Field(min_length=10, max_length=600)
    campos_faltantes: list[CampoFaltante]
    fuente: str | None
    falta_informacion: bool
    registrar: bool
    requiere_aprobacion: Literal[True]  # nada se escribe sin aprobación humana
    confianza: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def reglas_de_negocio(self):
        if self.fuente is None and not self.falta_informacion:
            raise ValueError("falta_informacion debe ser true cuando no hay fuente")
        if self.registrar and self.intencion in (Intencion.no_clara, Intencion.fuera_de_tema):
            raise ValueError("registrar debe ser false si la intención es no_clara o fuera_de_tema")
        return self
