#! /bin/sh

dir=${1:-.}
ref=$(node -p "require('./scripts/containers/manuals').sourceRef()") || exit 1
for i in $(find $dir -name "*.adoc" | grep pages ); do
    if grep "^:page-jupyter:" $i 1> /dev/null; then
        echo -n "Generating Jupyter Notebook for $i... "
        ipynb=$(echo $i | sed 's/.*\/pages\///' )
        dir=$(dirname $ipynb)
        mkdir -p jupyter/$dir
        asciidoctor -r asciidoctor-jupyter -b jupyter -a "feelpp-git-tag=$ref" $i -o jupyter/$dir/$(basename $ipynb .adoc).ipynb
        echo "jupyter/$dir/$(basename $ipynb .adoc).ipynb created"
    fi;
done
