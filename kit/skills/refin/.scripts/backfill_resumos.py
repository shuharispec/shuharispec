import sys
import json
import os
import glob
import re
from datetime import datetime, timezone

def extract_summary(filepath):
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read(2000)
            
        # Tenta achar formato BDD
        match = re.search(r'\*\*(?:Como|Como:?)\*\*(.*?)\*\*(?:Quero|Quero:?)\*\*(.*?)\*\*(?:Para|Para:?)\*\*(.*?)(?:\n---|\n\*\*|$)', content, re.DOTALL | re.IGNORECASE)
        if match:
            como = match.group(1).strip()
            quero = match.group(2).strip()
            para = match.group(3).strip()
            como = re.sub(r'[*_#]', '', como).replace('\\', '').strip()
            quero = re.sub(r'[*_#]', '', quero).replace('\\', '').strip()
            para = re.sub(r'[*_#]', '', para).replace('\\', '').strip()
            return f"Como {como}, quero {quero}, para {para}"
            
        # Fallback: primeiro paragrafo relevante
        lines = content.split('\n')
        for line in lines:
            line = line.strip()
            if line and not line.startswith('#') and not line.startswith('---') and not line.startswith('!['):
                clean = re.sub(r'[*_]', '', line).replace('\\', '').strip()
                if len(clean) > 20:
                    return clean[:250] + ('...' if len(clean) > 250 else '')
                    
        return ""
    except Exception:
        return ""

def main(project_path):
    historias_path = os.path.join(project_path, 'plan', 'historias.json')
    wiki_path = os.path.join(os.path.dirname(os.path.abspath(project_path)), 'rgmf-ccv-ug.wiki')

    if not os.path.exists(historias_path):
        print(f"File not found: {historias_path}")
        return 1

    if not os.path.exists(wiki_path):
        print(f"Wiki directory not found: {wiki_path}")
        return 1

    try:
        with open(historias_path, 'r', encoding='utf-8') as f:
            historias = json.load(f)
    except Exception as e:
        print(f"Error reading {historias_path}: {e}")
        return 1

    # Map all HU files in wiki
    hu_files = glob.glob(os.path.join(wiki_path, 'HU*.md'))
    hu_file_map = {}
    for filepath in hu_files:
        basename = os.path.basename(filepath)
        parts = basename.split('-')
        if parts:
            hu_id = parts[0]
            hu_file_map[hu_id] = filepath

    updated_count = 0

    for h in historias:
        hu_id = h.get('ID')
        if not hu_id:
            continue
        
        filepath = hu_file_map.get(hu_id)
        if not filepath:
            continue
        
        # We backfill if LastModified is missing or Resumo is empty
        needs_update = False
        
        if 'LastModified' not in h:
            mtime = os.path.getmtime(filepath)
            file_dt = datetime.fromtimestamp(mtime, tz=timezone.utc)
            # Format as ISO8601
            iso_format = file_dt.isoformat()
            if '+00:00' in iso_format:
                iso_format = iso_format.replace('+00:00', 'Z')
            h['LastModified'] = iso_format
            needs_update = True
            
        if not h.get('Resumo'):
            novo_resumo = extract_summary(filepath)
            if novo_resumo and h.get('Resumo') != novo_resumo:
                h['Resumo'] = novo_resumo
                needs_update = True
            
        if needs_update:
            updated_count += 1

    if updated_count > 0:
        try:
            with open(historias_path, 'w', encoding='utf-8') as f:
                json.dump(historias, f, ensure_ascii=False, indent=4)
            print(f"Sucesso! {updated_count} HUs foram atualizadas com LastModified e Resumo no historias.json.")
        except Exception as e:
            print(f"Erro ao salvar {historias_path}: {e}")
            return 1
    else:
        print("Nenhuma HU precisava de backfill.")
        
    return 0

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: backfill_resumos.py <project_path>")
        sys.exit(1)
    
    project_path = sys.argv[1]
    sys.exit(main(project_path))
