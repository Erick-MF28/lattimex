"""Compatibilidad: la carga de catálogo vive ahora en la herramienta del implementador.

    py implementador.py --login USUARIO catalogo --vehiculos plantillas/vehiculos.csv --operarios plantillas/operarios.csv
"""
import sys

from implementador import main

if __name__ == "__main__":
    raise SystemExit(main(["catalogo", *sys.argv[1:]] if "--login" not in sys.argv else sys.argv[1:]))
