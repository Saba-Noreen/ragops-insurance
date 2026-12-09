import fitz, glob

for f in glob.glob("data/pdfs/*.pdf"):
    d = fitz.open(f)
    with open(f.replace(".pdf", ".txt"), "w", encoding="utf-8") as out:
        for i, p in enumerate(d, 1):
            out.write(f"\n=== PAGE {i} ===\n{p.get_text()}")
    print("wrote", f.replace(".pdf", ".txt"), len(d), "pages")
