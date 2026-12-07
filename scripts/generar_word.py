import argparse
import re
from pathlib import Path
from docx import Document

PLANTILLA_DEFAULT = Path(
    r"C:\Users\usuario\.gemini\antigravity\scratch\oficina-tecnica-caes\plantilles\plantilla-memoria.docx"
)


def netejar_cos_document(doc: Document) -> None:
    """Elimina els paràgrafs i taules del cos mantenint seccions, marges, capçaleres i estils."""
    body = doc.element.body
    for child in list(body):
        if not child.tag.endswith("sectPr"):
            body.remove(child)


def afegir_text_sense_marques(paragraf, text: str) -> None:
    """Afegeix text net respectant l'estil del paràgraf de la plantilla."""
    parts = re.split(r"(\*\*.*?\*\*|`.*?`)", text)
    for part in parts:
        if part.startswith("**") and part.endswith("**"):
            run = paragraf.add_run(part[2:-2])
            run.bold = True
        elif part.startswith("`") and part.endswith("`"):
            paragraf.add_run(part[1:-1])
        else:
            paragraf.add_run(part)


def md_a_docx(md_path: Path, docx_path: Path, plantilla_path: Path = PLANTILLA_DEFAULT) -> None:
    """Converteix una memòria tècnica en Markdown a Word (.docx) usant la plantilla oficial."""
    if plantilla_path.exists():
        doc = Document(str(plantilla_path))
        netejar_cos_document(doc)
    else:
        doc = Document()

    linies = md_path.read_text(encoding="utf-8").splitlines()

    for linia in linies:
        s = linia.strip()
        if not s:
            continue
        if s.startswith("# "):
            doc.add_heading(s[2:].strip(), level=1)
        elif s.startswith("## "):
            doc.add_heading(s[3:].strip(), level=2)
        elif s.startswith("### "):
            doc.add_heading(s[4:].strip(), level=3)
        elif s.startswith("- "):
            estil_llista = next((n for n in ("List Bullet", "Lista con viñetas", "Llista amb pics") if n in doc.styles), None)
            if estil_llista:
                p = doc.add_paragraph(style=estil_llista)
                afegir_text_sense_marques(p, s[2:].strip())
            else:
                p = doc.add_paragraph()
                afegir_text_sense_marques(p, "• " + s[2:].strip())
        else:
            p = doc.add_paragraph()
            afegir_text_sense_marques(p, s)

    docx_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(docx_path))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Converteix memòria .md a Word .docx amb plantilla")
    parser.add_argument("input_md", help="Ruta al fitxer .md")
    parser.add_argument("-o", "--output", help="Ruta al fitxer .docx de sortida")
    args = parser.parse_args()

    in_p = Path(args.input_md)
    out_p = Path(args.output) if args.output else in_p.with_suffix(".docx")
    md_a_docx(in_p, out_p)
    print(f"Generat amb plantilla: {out_p}")
