import sys
if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')
import json
import os
import glob
from datetime import datetime, timezone

def main(project_path):
    historias_path = os.path.join(project_path, 'plan', 'historias.json')
    # wiki is adjacent to rgmf-plan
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

    out_of_sync = []

    for h in historias:
        hu_id = h.get('ID')
        if not hu_id:
            continue
        
        filepath = hu_file_map.get(hu_id)
        if not filepath:
            continue
        
        # Get modification time of file in UTC
        mtime = os.path.getmtime(filepath)
        file_dt = datetime.fromtimestamp(mtime, tz=timezone.utc)

        last_mod_str = h.get('LastModified')
        
        if not last_mod_str:
            out_of_sync.append(f"{hu_id} (Falta LastModified no JSON)")
            continue
        
        try:
            # Parse ISO8601
            clean_str = last_mod_str.replace('Z', '+00:00')
            json_dt = datetime.fromisoformat(clean_str)
            
            # Allow a 5 seconds buffer
            if (file_dt - json_dt).total_seconds() > 5:
                out_of_sync.append(f"{hu_id} (O arquivo Markdown é mais recente que a data do JSON)")
        except ValueError:
            out_of_sync.append(f"{hu_id} (Formato inválido de LastModified: {last_mod_str})")

    if out_of_sync:
        print("❌ HUs fora de sincronia detectadas! O arquivo .md foi alterado manualmente ou o JSON está desatualizado.")
        for item in out_of_sync:
            print(f"  - {item}")
        print("\nPara corrigir, rode o script `backfill_resumos.py` ou edite via comando `/refin plan`.")
        return 1
    
    print("✅ Todas as HUs estão sincronizadas no historias.json.")
    return 0

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: check_hus_sync.py <project_path>")
        sys.exit(1)
    
    project_path = sys.argv[1]
    sys.exit(main(project_path))
