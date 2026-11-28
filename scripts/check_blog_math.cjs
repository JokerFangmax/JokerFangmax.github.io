// Install mathjax-full@3.2.2 in a temporary directory; set NODE_PATH to its node_modules.
const fs=require('fs');
const {mathjax}=require('mathjax-full/js/mathjax.js');
const {TeX}=require('mathjax-full/js/input/tex.js');
const {SVG}=require('mathjax-full/js/output/svg.js');
const {liteAdaptor}=require('mathjax-full/js/adaptors/liteAdaptor.js');
const {RegisterHTMLHandler}=require('mathjax-full/js/handlers/html.js');
const {AllPackages}=require('mathjax-full/js/input/tex/AllPackages.js');
const adaptor=liteAdaptor();RegisterHTMLHandler(adaptor);
let errors=[];let current;
const tex=new TeX({packages:AllPackages.filter(x=>!['noerrors','noundefined'].includes(x)),formatError:(jax,error)=>{errors.push({page:current.page,tex:current.tex,error:error.message});return jax.formatError(error)}});
const doc=mathjax.document('',{InputJax:tex,OutputJax:new SVG({fontCache:'none'})});
const rows=JSON.parse(fs.readFileSync(process.argv[2] || '/tmp/blog-math.json','utf8'));
for(current of rows){try{const node=doc.convert(current.tex,{display:current.display});const html=adaptor.outerHTML(node);if(html.includes('data-mjx-error')&&!errors.some(e=>e.tex===current.tex&&e.page===current.page))errors.push({page:current.page,tex:current.tex,error:'merror'});}catch(e){errors.push({page:current.page,tex:current.tex,error:e.message});}}
fs.writeFileSync(process.argv[3] || '/tmp/blog-math-errors.json',JSON.stringify(errors,null,2));console.log(JSON.stringify({formulas:rows.length,errors:errors.length}));console.log(JSON.stringify(errors.slice(0,18),null,2));
