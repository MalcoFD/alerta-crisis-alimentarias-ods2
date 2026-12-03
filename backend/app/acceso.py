"""Contraseña compartida opcional. Sin CLAVE_ACCESO la API queda abierta, como en local."""

import math
from hmac import compare_digest
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .gemini import Limitador

# /health lo usan ECS y el panel; / solo redirige a la documentación.
RUTAS_LIBRES = {"/", "/health"}
FALLOS_POR_MINUTO = 10


def crear_guardia(clave, identificar):
    """Dependencia que exige `Authorization: Bearer <clave>` y frena los intentos repetidos."""
    fallos = Limitador(FALLOS_POR_MINUTO)
    portador = HTTPBearer(auto_error=False)

    def guardia(
        request: Request, credencial: Annotated[HTTPAuthorizationCredentials | None, Depends(portador)]
    ):
        if not clave or request.scope["route"].path in RUTAS_LIBRES:
            return
        if credencial is None:
            raise HTTPException(401, "Escribe la contraseña de acceso.")
        cliente = identificar(request)
        espera = fallos.espera(cliente)
        if espera:
            raise HTTPException(
                429, "Demasiados intentos. Espera un minuto.", headers={"Retry-After": str(math.ceil(espera))}
            )
        if not compare_digest(credencial.credentials.encode(), clave.encode()):
            fallos.reservar(cliente)
            raise HTTPException(401, "Contraseña incorrecta.")

    return guardia
