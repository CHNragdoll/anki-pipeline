#!/bin/bash
# Run from the platform root with the source archive and a disposable directory.
set -eu
work=$(mkdir -p "$2" && cd "$2" && pwd)
mkdir -p "$work/tex" "$work/fig"
unzip -oq "$1" -d "$work/tex"
(
 cd "$work/tex"
 for pass in 1 2 3; do
   xelatex -no-pdf -no-shell-escape -interaction=nonstopmode -halt-on-error main.tex >"../pass$pass.log"
 done
 cp main.aux flow.aux
 cp main.toc flow.toc
 awk 'NR==2{print "\\def\\pgfsysdriver{pgfsys-dvisvgm.def}"}{print}' main.tex >flow.tex
 cat > ../markers.tex <<'TEX'
\def\mathstopmark{\special{dvisvgm:raw <desc>endmath</desc>}}
\everymath\expandafter{\the\everymath\special{dvisvgm:raw <desc>math</desc>}\aftergroup\mathstopmark}
TEX
 sed '/^\\begin{document}/r ../markers.tex' flow.tex > marked.tex
 cp marked.tex flow.tex
 xelatex -no-pdf -no-shell-escape -interaction=nonstopmode -halt-on-error flow.tex >../flow.log
 grep -q '239 pages' ../flow.log
 dvisvgm --no-fonts --bbox=papersize --page=2- --precision=3 -o ../fig/%p.svg flow.xdv
)
python3 tools/math_flow.py "$work/fig"
