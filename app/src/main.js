import { mount } from 'svelte';
import App from './App.svelte';
import '@fontsource-variable/inter';
import '@fontsource-variable/geist';
import '@fontsource-variable/fraunces';
import '@fontsource/instrument-serif';
import './app.css';
import './lib/theme.svelte.js';
import { installCopyButtons } from './lib/markdown.js';

installCopyButtons();

mount(App, { target: document.getElementById('app') });

if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(() => {});
}
