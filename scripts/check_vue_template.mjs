import fs from 'node:fs';
import path from 'node:path';
import { compile } from '@vue/compiler-dom';

const templatePath = path.resolve('templates/game.html');
const html = fs.readFileSync(templatePath, 'utf8');
const appMatch = html.match(/<div id="app" v-cloak>([\s\S]*?)<\/div>\s*\n\s*<script src=/);
const scriptMatch = html.match(/<script>\s*([\s\S]*?)<\/script>\s*<\/body>/);

if (!appMatch) {
  throw new Error('未找到 #app Vue 模板');
}

if (!scriptMatch) {
  throw new Error('未找到内联 Vue 脚本');
}

compile(appMatch[1], { mode: 'module' });
new Function(scriptMatch[1]);

console.log('Vue 模板和浏览器端脚本语法检查通过');
