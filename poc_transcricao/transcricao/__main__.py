import sys

from .cli import InterfaceDeLinhaDeComando

if __name__ == "__main__":
    sys.exit(InterfaceDeLinhaDeComando.from_settings().executar(sys.argv[1:]))
