"""Genera la guía de implementación en PDF (español e inglés) con el formato de las guías de paper/.

    python paper/guia_implementacion.py        # escribe los .tex y, si hay pdflatex, los PDF

El texto sale de docs/GUIA_IMPLEMENTACION.md y docs/en/IMPLEMENTATION_GUIDE.md: se corrige ahí, no en el .tex.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
PAPER = RAIZ / "paper"
WEB = "https://github.com/Erick-MF28/lattimex/blob/main/"
VERSION = re.search(r'__version__ = "([^"]+)"', (RAIZ / "lattimex/__init__.py").read_text(encoding="utf-8"))[1]
ANCHO = 88                                   # caracteres por línea en los recuadros de comandos

IDIOMAS = {
    "es": dict(
        fuente="docs/GUIA_IMPLEMENTACION.md", salida="guia_implementacion", babel="spanish,es-noshorthands,es-nodecimaldot,es-tabla",
        titulo="Guía de implementación de Comercial Planner",
        subtitulo="Del instalador a la primera operación optimizada:\\\\ cuentas, centros de distribución, mapa, flota y red",
        lugar="LATTIMEX · Querétaro, México", fecha="Diciembre de 2026 · versión",
        aviso="Si actualiza desde una versión anterior", cuidado="Precaución", comando="PowerShell", seccion="sección",
        continua=("Los comandos se escriben en PowerShell. Cuando un comando es largo, su línea termina con un acento grave "
                  "({}) y sigue en la siguiente: cópielo completo, con todas sus líneas."),
        lista="Lista de revisión",
        figuras={
            ("1", 6): [("inicio_es", .4, "Primer arranque: el Planner funciona y todavía no tiene cuentas.")],
            ("6.2", 0): [("flota-3d", .72, "Flota › Unidades: ficha de una unidad con su caja de carga y su modelo 3D.")],
            ("8", 2): [("rutas-mapa", .72, "Optimización: rutas sobre las calles, con unidad, operario, costo y ocupación. Datos de demostración. "
                                          "Teselas © Esri; calles © colaboradores de OpenStreetMap.")],
            ("8", 3): [("acomodo-3d", .72, "Carga y despacho: acomodo 3D verificado y lista de descarga por parada."),
                       ("hoja-carga", .4, "Hoja de carga con folio: posición de cada caja por tramo, carril y nivel.")],
        }),
    "en": dict(
        fuente="docs/en/IMPLEMENTATION_GUIDE.md", salida="implementation_guide_en", babel="english",
        titulo="Comercial Planner implementation guide",
        subtitulo="From the installer to the first optimized operation:\\\\ accounts, depots, map, fleet and network",
        lugar="LATTIMEX · Querétaro, Mexico", fecha="December 2026 · version",
        aviso="If you are upgrading", cuidado="Warning", comando="PowerShell", seccion="section",
        continua=("Commands are typed in PowerShell. When a command is long, its line ends with a backtick ({}) and continues "
                  "on the next one: copy all of its lines."),
        lista="Checklist",
        figuras={
            ("1", 6): [("inicio_en", .4, "First start: the Planner is running and has no accounts yet.")],
            ("6.2", 0): [("flota-3d", .72, "Fleet › Vehicles: a vehicle with its cargo box and 3D model (Spanish interface).")],
            ("8", 2): [("rutas-mapa", .72, "Optimization: routes on real streets, with vehicle, driver, cost and load. Demo data, Spanish interface. "
                                          "Tiles © Esri; streets © OpenStreetMap contributors.")],
            ("8", 3): [("acomodo-3d", .72, "Loading and dispatch: checked 3D loading plan and unloading list per stop."),
                       ("hoja-carga", .4, "Numbered loading sheet: position of each box by section, lane and level.")],
        }),
}

ESPECIAL = {"\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "$": r"\$", "&": r"\&", "#": r"\#", "%": r"\%", "_": r"\_",
            "^": r"\textasciicircum{}", "~": r"\textasciitilde{}", "→": r"$\rightarrow$", "÷": r"$\div$", "·": r"\textperiodcentered{}",
            "…": "...", "©": r"\textcopyright{}", "“": "``", "”": "''", "’": "'"}


def esc(texto: str) -> str:
    return "".join(ESPECIAL.get(c, c) for c in texto)


def codigo(texto: str, cortes: bool = True) -> str:
    """Texto literal: comillas rectas, guiones sin ligaduras y, si se pide, puntos donde la línea puede partirse."""
    out = []
    for i, c in enumerate(texto):
        t = {'"': r"\textquotedbl{}", "-": "-{}", "`": r"\textasciigrave{}", " ": r"\ "}.get(c) or ESPECIAL.get(c, c)
        out.append(t)
        if cortes and (c in "\\/_, " or (c == "-" and i and texto[i - 1] not in "- " and texto[i + 1:i + 2] not in ("", "-"))):
            out.append(r"\allowbreak{}")
    return "".join(out)


def linea(texto: str, cfg: dict) -> str:
    """Negritas, código, enlaces y referencias a secciones dentro de un párrafo."""
    piezas: list[str] = []

    def guardar(tex: str) -> str:
        piezas.append(tex)
        return f"\0{len(piezas) - 1}\0"

    def enlace(m) -> str:
        nombre, destino = m[1], m[2]
        if not re.match(r"https?:|mailto:", destino):
            ruta, _, ancla = destino.partition("#")
            destino = WEB + ((RAIZ / cfg["fuente"]).parent / ruta).resolve().relative_to(RAIZ).as_posix() + (f"#{ancla}" if ancla else "")
        return guardar(rf"\href{{{destino.replace('#', chr(92) + '#').replace('%', chr(92) + '%')}}}{{{linea(nombre, cfg)}}}")

    texto = re.sub(r"`([^`]+)`", lambda m: guardar(rf"\codigo{{{codigo(m[1])}}}"), texto)
    texto = re.sub(r"\[((?:[^\]\0]|\0\d+\0)+)\]\(([^)]+)\)", enlace, texto)
    texto = re.sub(rf"\b{cfg['seccion']} (\d+(?:\.\d+)?)", lambda m: guardar(rf"{cfg['seccion']}~\ref{{sec:{m[1]}}}"), texto)
    texto = esc(texto)
    texto = re.sub(r"\*\*(.+?)\*\*", r"\\textbf{\1}", texto)
    texto = re.sub(r'"([^"]*)"', r"``\1''", texto)
    while re.search("\0\\d+\0", texto):
        texto = re.sub("\0(\\d+)\0", lambda m: piezas[int(m[1])], texto)
    return texto


def comandos(lineas: list[str], cfg: dict) -> str:
    out = []
    for cruda in lineas:
        orden, _, nota = cruda.partition(" #")
        orden = orden.rstrip()
        if nota:
            out.append(r"\textcolor{black!55}{" + codigo("# " + nota.strip(), False) + "}")
        partes, actual = [], ""
        for trozo in re.split(r"(?= --)", orden):              # se parte sólo antes de una opción
            if actual and len(actual) + len(trozo) > ANCHO - 2:
                partes.append(actual + " `")
                actual = "   " + trozo
            else:
                actual += trozo
        out += [codigo(p, False) for p in partes + [actual]]
    cuerpo = "\\\\\n".join(rf"\mbox{{{x}}}" for x in out)
    return f"\\begin{{comando}}\n{cuerpo}\n\\end{{comando}}"


def figuras(clave, cfg: dict) -> list[str]:
    return ["\\begin{figure}[H]\n\\centering\n"
            rf"{{\setlength{{\fboxsep}}{{0pt}}\setlength{{\fboxrule}}{{.4pt}}\fcolorbox{{black!25}}{{white}}{{\includegraphics[width={ancho}\textwidth]{{figuras/implementacion/{f}.jpg}}}}}}"
            f"\n\\caption{{{linea(pie, cfg)}}}\n\\end{{figure}}" for f, ancho, pie in cfg["figuras"].get(clave, [])]


def tabla(filas: list[list[str]], cfg: dict) -> str:
    n = len(filas[0])
    pesos = [max(max(len(f[i]) for f in filas), 8) ** .5 for i in range(n)]
    anchos = [max(.2, p / sum(pesos)) for p in pesos]
    anchos = [a / sum(anchos) for a in anchos]
    cols = "".join(rf">{{\raggedright\arraybackslash}}p{{\dimexpr {a:.3f}\textwidth-2\tabcolsep\relax}}" for a in anchos)
    cuerpo = [" & ".join(rf"\textbf{{{linea(c, cfg)}}}" for c in filas[0]) + r" \\ \midrule"]
    cuerpo += [" & ".join(linea(c, cfg) for c in f) + r" \\ \addlinespace[3pt]" for f in filas[1:]]
    return "\\begin{center}\\small\n\\begin{tabular}{@{}" + cols + "@{}}\n\\toprule\n" + "\n".join(cuerpo) + "\n\\bottomrule\n\\end{tabular}\n\\end{center}"


def cuerpo(cfg: dict) -> tuple[str, str]:
    lineas = (RAIZ / cfg["fuente"]).read_text(encoding="utf-8").split("\n")
    out: list[str] = []
    resumen: list[str] = []
    seccion, i = "", 0
    while i < len(lineas):
        l = lineas[i]
        if m := re.match(r"(##+) (\d+(?:\.\d+)?)\.? (.*)", l):
            seccion = m[2]
            sig = next(j for j in range(i + 1, len(lineas)) if lineas[j].strip())        # el título no queda solo al pie
            caja = next((lineas.index("```", j + 1) - j for j in (sig, sig + 2) if lineas[j].startswith("```")), 0)
            out.append(rf"\reserva{{{9 + caja + len(lineas[sig]) // 90}\baselineskip}}")
            out.append(rf"\{'section' if len(m[1]) == 2 else 'subsection'}{{{linea(m[3], cfg)}}}\label{{sec:{seccion}}}")
        elif l.startswith("```"):
            j = lineas.index("```", i + 1)
            out.append(comandos(lineas[i + 1:j], cfg))
            i = j
        elif l.startswith("|"):
            filas = []
            while lineas[i].startswith("|"):
                filas.append([c.strip() for c in re.split(r"(?<!\\)\|", lineas[i].strip()[1:-1])])
                i += 1
            out.append(tabla([filas[0], *filas[2:]], cfg))
            continue
        elif l.startswith(">"):
            bloque = []
            while lineas[i].startswith(">"):
                bloque.append(lineas[i][1:].strip())
                i += 1
            precaucion = bloque[0].startswith("[!")
            texto = linea(" ".join(bloque[precaucion:]), cfg)
            out.append(f"\\begin{{precaucion}}\n{texto}\n\\end{{precaucion}}" if precaucion else texto)
            continue
        elif re.match(r"\d+\. |- ", l):
            orden = l[0] != "-"
            tipo, opciones = ("enumerate", "") if orden else ("itemize", r"label=$\square$," if seccion == "9" else "")
            out.append(rf"\begin{{{tipo}}}[{opciones}leftmargin=1.7em,itemsep=2pt]")
            n = 0
            while i < len(lineas) and re.match(r"\d+\. |- ", lineas[i]):
                n += 1
                largo = max((len(c) for c in re.findall(r"`([^`]+)`", lineas[i])), default=0)      # un comando largo no se justifica
                out.append(r"\item " + (r"\raggedright " if largo > 40 else "") + linea(re.sub(r"^(\d+\.|-) ", "", lineas[i]), cfg))
                if orden:
                    out += figuras((seccion, n), cfg)
                i += 1
            out.append(rf"\end{{{tipo}}}")
            continue
        elif l.startswith("# ") or l.startswith("📄"):
            pass
        elif l.strip():
            if not seccion and l.startswith("**"):
                aviso = re.sub(r"^\*\*.+?\*\* ", "", l)
                out.append(f"\\begin{{aviso}}\n{linea(aviso, cfg)}\n\\end{{aviso}}")
            elif not seccion:
                resumen.append(linea(l, cfg))
            else:
                if l.endswith(":") and lineas[i + 2].startswith("```") and not out[-1].startswith("\\s"):      # el párrafo no se separa de su comando
                    out.append(rf"\reserva{{{len(l) // 90 + 8}\baselineskip}}")
                out.append(linea(l, cfg))
                if (seccion, 0) in cfg["figuras"] and not lineas[i + 1].strip() and l.endswith("."):
                    out += figuras((seccion, 0), cfg)
        i += 1
    return "\n\n".join(resumen), "\n\n".join(out)


def documento(cfg: dict) -> str:
    resumen, texto = cuerpo(cfg)
    aviso, resto = re.split(r"\\reserva\{[^}]*\}\s*\\section", texto, maxsplit=1)
    lugar, fecha = (cfg[k].replace("·", r"\textperiodcentered{}") for k in ("lugar", "fecha"))
    continua = cfg["continua"].format(r"\codigo{\textasciigrave{}}")
    return rf"""% =========================================================================
% Guía de implementación de Comercial Planner (repositorio LATTIMEX)
% SPDX-License-Identifier: CC-BY-4.0
% GENERADO por paper/guia_implementacion.py desde {cfg['fuente']}. No editar a mano.
% =========================================================================
\documentclass[11pt,a4paper]{{article}}
\input{{glyphtounicode}}\pdfgentounicode=1
\usepackage[T1]{{fontenc}}
\usepackage{{lmodern}}
\usepackage[{cfg['babel']}]{{babel}}
\usepackage[margin=2.4cm]{{geometry}}
\usepackage{{microtype}}
\DisableLigatures{{encoding=T1,family=tt*}}
\DeclareMicrotypeSet*[protrusion]{{sincodigo}}{{encoding=*,family={{rm*,sf*}}}}
\usepackage{{etoolbox}}
\usepackage{{amssymb}}
\usepackage{{booktabs}}
\usepackage{{array}}
\usepackage{{graphicx}}
\usepackage{{float}}
\usepackage[font=small,labelfont=bf]{{caption}}
\usepackage{{enumitem}}
\usepackage[dvipsnames]{{xcolor}}
\usepackage[most]{{tcolorbox}}
\usepackage{{url}}
\usepackage[colorlinks=true,linkcolor=MidnightBlue,urlcolor=MidnightBlue]{{hyperref}}

% --- Recuadros de las guías anteriores ------------------------------------
\definecolor{{sendared}}{{RGB}}{{210,75,50}}
\definecolor{{sendagreen}}{{RGB}}{{11,131,96}}
\newtcolorbox{{aviso}}{{enhanced,breakable,colback=sendagreen!6,colframe=sendagreen!70!black,
  fonttitle=\bfseries,title={{{cfg['aviso']}}},left=6pt,right=6pt,top=4pt,bottom=4pt}}
\newtcolorbox{{precaucion}}{{enhanced,breakable,colback=sendared!6,colframe=sendared!85!black,
  fonttitle=\bfseries,title={{{cfg['cuidado']}}},left=6pt,right=6pt,top=4pt,bottom=4pt}}
\newtcolorbox{{comando}}{{enhanced,colback=gray!6,colframe=gray!60!black,fonttitle=\bfseries\small,
  title={{{cfg['comando']}}},left=6pt,right=6pt,top=4pt,bottom=4pt,fontupper=\ttfamily\footnotesize,before upper=\raggedright\parindent0pt}}
\newcommand{{\codigo}}[1]{{{{\ttfamily\small #1}}}}
\emergencystretch=2em

\title{{\textbf{{{cfg['titulo']}}}\\[0.4em]
\large {cfg['subtitulo']}}}
\author{{Erick Martínez\\
\small {lugar}\\
\small \texttt{{contacto@lattimex.com}} \textperiodcentered{{}} \texttt{{https://lattimex.com}}}}
\date{{{fecha} {VERSION}}}
\hypersetup{{pdftitle={{{cfg['titulo']} {VERSION}}},pdfauthor={{Erick Martínez (LATTIMEX)}}}}

% Salta de página sólo si queda menos espacio del indicado.
\newcommand{{\reserva}}[1]{{\par\penalty0\begingroup\dimen0=\pagegoal\advance\dimen0-\pagetotal
  \ifdim\dimen0<#1\relax\ifdim\dimen0>0pt\vfil\break\fi\fi\endgroup}}

\makeatletter
\patchcmd{{\l@section}}{{1.0em}}{{.42em}}{{}}{{}}
\patchcmd{{\l@section}}{{1.5em}}{{1.9em}}{{}}{{}}
\def\ps@licenciaguia{{%
  \let\@oddhead\@empty
  \let\@evenhead\@empty
  \def\@oddfoot{{\vtop{{\offinterlineskip%
    \hbox to\textwidth{{\hfil\thepage\hfil}}%
    \vskip5pt
    \hbox to\textwidth{{\hfil\scriptsize\textcopyright{{}} 2026 Erick Martínez (LATTIMEX).
      CC BY 4.0: \url{{https://creativecommons.org/licenses/by/4.0/}}\hfil}}}}}}%
  \let\@evenfoot\@oddfoot
}}
\makeatother

\begin{{document}}
\maketitle
\thispagestyle{{licenciaguia}}

\begin{{abstract}}
\setlength{{\parskip}}{{4pt}}
{resumen}
\end{{abstract}}

{{\setlength{{\parskip}}{{0pt}}\tableofcontents}}
\newpage

{aviso}
\noindent {continua}

\setcounter{{section}}{{-1}}
\section{resto}

\end{{document}}
"""


def main() -> int:
    pdflatex = shutil.which("pdflatex")
    for cfg in IDIOMAS.values():
        tex = PAPER / f"{cfg['salida']}.tex"
        tex.write_text(documento(cfg), encoding="utf-8", newline="\n")
        if not pdflatex:
            print(f"{tex.name} escrito; falta pdflatex para el PDF")
            continue
        for _ in range(3):                                      # índice y referencias
            r = subprocess.run([pdflatex, "-interaction=nonstopmode", "-halt-on-error", tex.name], cwd=PAPER,
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
            if r.returncode:
                print(r.stdout[-2500:])
                return 1
        print(f"{tex.with_suffix('.pdf').name}: {tex.with_suffix('.pdf').stat().st_size // 1024} KB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
