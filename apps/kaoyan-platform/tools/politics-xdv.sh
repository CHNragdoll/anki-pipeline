#!/bin/bash
set -eu
tools="$(cd "$(dirname "$0")" && pwd)"
cd "$1"
if [ ! -s notes.aux ]; then
 xelatex -no-shell-escape -no-pdf -interaction=nonstopmode -halt-on-error notes.tex > first.log.txt
fi
cp notes.aux web.aux
python3 - "$tools" <<'PY'
from pathlib import Path
import sys
s=Path('notes.tex').read_text()
s=r'\def\pgfsysdriver{pgfsys-dvisvgm.def}'+'\n'+s.replace(r'\begin{document}',(Path(sys.argv[1])/'politics-web.tex').read_text()+r'\begin{document}')
# Syllabus is an independent attachment supplied as PDF by the author.
Path('web.tex').write_text(s.split(r'\includepdf[')[0]+r'\end{document}')
PY
xelatex -no-shell-escape -no-pdf -interaction=nonstopmode -halt-on-error web.tex > second.log.txt
mkdir -p rendered
dvisvgm --no-fonts --bbox=papersize --page=2- -o 'rendered/%p.svg' web.xdv >dvi.log 2>&1
# Resolve printed references against the web pagination.
cp web.aux contents.aux
sed '/^\\PoliticsDirectoryPageLabel{directory-end}/q' web.tex > contents.tex
printf '\n\\endgroup\\clearpage\\end{document}\n' >> contents.tex
xelatex -no-shell-escape -no-pdf -interaction=nonstopmode -halt-on-error contents.tex > contents.log.txt
dvisvgm --no-fonts --bbox=papersize --page=2- -o 'rendered/%3p.svg' contents.xdv >contents-svg.log 2>&1
