const fs = require('fs');
const { JSDOM } = require('jsdom');
const yargs = require('yargs/yargs');
const { hideBin } = require('yargs/helpers');

const argv = yargs(hideBin(process.argv))
    .option('input', {
        alias: 'i',
        description: 'Input HTML file (the dump)',
        type: 'string',
        demandOption: true
    })
    .option('selector', {
        alias: 's',
        description: 'CSS selector of the main element to extract (e.g. #dvPesquisa)',
        type: 'string',
        demandOption: true
    })
    .option('id', {
        alias: 'w', // wrapper
        description: 'The unique ID for this screen (e.g. dv-listar-veiculos)',
        type: 'string',
        demandOption: true
    })
    .option('output', {
        alias: 'o',
        description: 'Output HTML file',
        type: 'string',
        demandOption: true
    })
    .argv;

const inputFile = argv.input;
const selector = argv.selector;
const wrapperId = argv.id;
const outputFile = argv.output;

let content;
try {
    content = fs.readFileSync(inputFile, 'utf-8');
} catch (err) {
    console.error(`Error reading input file: ${err.message}`);
    process.exit(1);
}

const dom = new JSDOM(content);
const document = dom.window.document;

const mainDiv = document.querySelector(selector);
if (!mainDiv) {
    console.error(`Could not find element with selector: ${selector}`);
    process.exit(1);
}

// Ensure the wrapper element itself has the new ID
mainDiv.id = wrapperId;

// Recursively clean elements
function cleanElement(el) {
    if (el.nodeType === 1) { 
        const attrs = Array.from(el.attributes);
        for (let attr of attrs) {
            const name = attr.name;
            if (name.startsWith('_ngcontent-') || 
                name.startsWith('_nghost-') || 
                name.startsWith('ng-reflect-') ||
                name === 'ng-version') {
                el.removeAttribute(name);
            }
        }
        
        if (el.className && typeof el.className === 'string') {
            el.className = el.className.replace(/ng-star-inserted/g, '')
                                       .replace(/ng-untouched/g, '')
                                       .replace(/ng-pristine/g, '')
                                       .replace(/ng-valid/g, '')
                                       .replace(/ng-invalid/g, '')
                                       .replace(/ng-touched/g, '')
                                       .replace(/\s+/g, ' ')
                                       .trim();
        }

        // Clean comments
        for (let i = 0; i < el.childNodes.length; i++) {
            const child = el.childNodes[i];
            if (child.nodeType === 8) { 
                el.removeChild(child);
                i--;
            } else {
                cleanElement(child);
            }
        }
    }
}

cleanElement(mainDiv);

// Parse all styles and scope them to the wrapperId
let finalCss = '';
const styles = document.querySelectorAll('style');
styles.forEach(styleEl => {
    let text = styleEl.innerHTML;
    if (text.trim() !== '') {
        // Strip Angular identifiers entirely
        let cleanCss = text.replace(/\[_ngcontent-[a-zA-Z0-9-]+\]/g, '');
        cleanCss = cleanCss.replace(/\[_nghost-[a-zA-Z0-9-]+\]/g, '');
        
        // Strip comments to avoid parsing issues
        cleanCss = cleanCss.replace(/\/\*[\s\S]*?\*\//g, '');

        function parseCSS(cssString) {
            let out = '';
            let pos = 0;
            
            while (pos < cssString.length) {
                // Find next '{' not inside a string
                let nextOpen = -1;
                let inString = false;
                let stringChar = '';
                for (let i = pos; i < cssString.length; i++) {
                    let c = cssString[i];
                    if (!inString) {
                        if (c === '"' || c === "'") {
                            inString = true;
                            stringChar = c;
                        } else if (c === '{') {
                            nextOpen = i;
                            break;
                        }
                    } else {
                        if (c === '\\') i++;
                        else if (c === stringChar) inString = false;
                    }
                }
                
                if (nextOpen === -1) {
                    out += cssString.substring(pos);
                    break;
                }
                
                // Find matching '}'
                let end = -1;
                let depth = 0;
                inString = false;
                for (let i = nextOpen; i < cssString.length; i++) {
                    let c = cssString[i];
                    if (!inString) {
                        if (c === '"' || c === "'") {
                            inString = true;
                            stringChar = c;
                        } else if (c === '{') {
                            depth++;
                        } else if (c === '}') {
                            depth--;
                            if (depth === 0) {
                                end = i;
                                break;
                            }
                        }
                    } else {
                        if (c === '\\') i++;
                        else if (c === stringChar) inString = false;
                    }
                }
                
                if (end === -1) {
                    out += cssString.substring(pos);
                    break;
                }
                
                let selectorPart = cssString.substring(pos, nextOpen);
                let lastSemi = selectorPart.lastIndexOf(';');
                if (lastSemi !== -1) {
                    out += selectorPart.substring(0, lastSemi + 1) + '\n';
                    selectorPart = selectorPart.substring(lastSemi + 1);
                }
                
                let selector = selectorPart.trim();
                let body = cssString.substring(nextOpen + 1, end);
                
                if (selector.startsWith('@')) {
                    if (selector.startsWith('@font-face') || selector.startsWith('@keyframes') || selector.startsWith('@-webkit-keyframes')) {
                        out += selector + ' {' + body + '}\n';
                    } else {
                        let parsedBody = parseCSS(body);
                        out += selector + ' {\n' + parsedBody + '\n}\n';
                    }
                } else {
                    let scopedSelectors = selector.split(',').map(s => {
                        let st = s.trim();
                        if (st === '' || st === ':root') return st;
                        if (st.startsWith('#' + wrapperId)) return st;
                        return '#' + wrapperId + ' ' + st;
                    }).join(', ');
                    out += scopedSelectors + ' {' + body + '}\n';
                }
                
                pos = end + 1;
            }
            return out;
        }

        finalCss += parseCSS(cleanCss);
    }
});

let innerHtml = mainDiv.outerHTML;

// Fix absolute assets to relative ones
innerHtml = innerHtml.replace(/src="assets\//g, 'src="../assets/');
innerHtml = innerHtml.replace(/src="\/mgflorestas-ui\/assets\//g, 'src="../assets/');

const finalHtml = `
<link href="https://fonts.googleapis.com/icon?family=Material+Icons" rel="stylesheet">
<link rel="stylesheet" href="https://fonts.googleapis.com/css?family=Roboto:300,400,500&display=swap">
<link rel="stylesheet" href="../../components/layout-legacy.css">
<link rel="stylesheet" href="../../components/angular-globals.css">
<style>
/* CSS Scoped do Componente */
${finalCss}
#${wrapperId} {
    display: block;
    width: 100%;
}
</style>

<!-- A tela extraída e limpa -->
${innerHtml}

<script>
    if (window.registerStates) {
        window.registerStates(['Lista Preenchida'], 'Lista Preenchida');
    }
</script>
<script src="../../components/layout.js"></script>
`;

fs.writeFileSync(outputFile, finalHtml.trim(), 'utf-8');
console.log(`Successfully generated ${outputFile} with proper CSS scoping for #${wrapperId}`);
