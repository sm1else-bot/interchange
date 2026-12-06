import { mount } from 'svelte';
import 'maplibre-gl/dist/maplibre-gl.css';
import './style.css';
import App from './App.svelte';

const target = document.querySelector('#app');
if (!target) throw new Error('App mount element is missing.');
mount(App, { target });
