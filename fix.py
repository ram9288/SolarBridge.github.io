import re

with open('index.html', 'r', encoding='utf-8') as f:
    index_content = f.read()

sidebar_match = re.search(r'<aside class="sidebar">.*?</aside>', index_content, re.DOTALL)
sidebar_html = sidebar_match.group(0)

header_match = re.search(r'<header class="main-header"[^>]*>.*?</header>', index_content, re.DOTALL)
header_html = header_match.group(0)

def fix_file(filename, active_link_text):
    with open(filename, 'r', encoding='utf-8') as f:
        content = f.read()
    
    if 'href="css/admin.css"' not in content:
        content = content.replace('<link rel="stylesheet" href="css/style.css">', '<link rel="stylesheet" href="css/admin.css">\n    <link rel="stylesheet" href="css/style.css">')
    
    content = content.replace('<div class="app-container">', '<div class="dashboard-container">')
    content = re.sub(r'<aside class="sidebar.*?</aside>', sidebar_html, content, flags=re.DOTALL)
    
    # Remove active from all links in sidebar
    content = re.sub(r'class="nav-link active" style="(.*?)(?:background:var\(--clr-primary\); color:#000; font-weight:600;)(.*?)"', 
                     r'class="nav-link" style="\1color:var(--clr-text-muted);\2"', content)
                     
    # Make the specific link active
    link_pattern = r'(<a href="[^"]*" class="nav-link" style=")(.*?)(color:var\(--clr-text-muted\);)(.*?>\s*<i.*?</i>\s*' + active_link_text + r'\s*</a>)'
    
    def make_active(m):
        return m.group(1) + m.group(2) + 'background:var(--clr-primary); color:#000; font-weight:600;' + m.group(4)
        
    content = re.sub(link_pattern, make_active, content)
    
    content = re.sub(r'<header class="top-bar.*?</header>', header_html, content, flags=re.DOTALL)
    
    with open(filename, 'w', encoding='utf-8') as f:
        f.write(content)
    print('Fixed', filename)

fix_file('calculator.html', 'AI Diagnostic')
fix_file('directory.html', 'Tech Directory')
fix_file('vendor.html', 'Vendor Registry')
