#!/usr/bin/env bash
set -euo pipefail

pages=${1:?expected a module directory}/pages
output=${2:?expected a collector output directory}
ref=$(node -p "require('./scripts/containers/manuals').notebookSourceRef()")
edition=latest
if [[ ${ANTORA_ORIGIN_REFNAME:-} =~ ^v[0-9]+\.[0-9]+$ ]]; then
    edition=${ANTORA_ORIGIN_REFNAME#v}
fi
mkdir -p "$output"
find "$pages" -type f -name '*.adoc' -print0 | while IFS= read -r -d '' page; do
    grep -q '^:page-jupyter:' "$page" || continue
    relative=${page#"$pages/"}
    notebook="$output/${relative%.adoc}.ipynb"
    mkdir -p "$(dirname "$notebook")"
    asciidoctor -r asciidoctor-jupyter -b jupyter -a "feelpp-git-tag=$ref" -a "page-component-version=$edition" "$page" -o "$notebook"
done
