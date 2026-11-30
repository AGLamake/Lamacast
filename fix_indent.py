import os

filepath = r"d:\code\hll-geofences\python_rewrite\src\map_viewer.py"
with open(filepath, 'r', encoding='utf-8') as f:
    lines = f.readlines()

in_draw_map = False
for i in range(len(lines)):
    if lines[i].startswith("    def _draw_map_and_ui"):
        in_draw_map = True
        continue
        
    if in_draw_map and lines[i].startswith("    def _handle_auto_centering"):
        break
        
    if in_draw_map and i >= 3378: # 0-indexed, so 3378 corresponds to line 3379
        if lines[i].startswith("            "): # 12 spaces
            lines[i] = lines[i][4:]

with open(filepath, 'w', encoding='utf-8') as f:
    f.writelines(lines)

print("Fixed indentation.")
