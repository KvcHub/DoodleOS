import { $, followLook, host } from '../../ui/kit.js';
import { mover, css } from './view.js';
followLook();
document.head.append(Object.assign(document.createElement('style'), { textContent: css }));
mover($('#box'));
host({ type: 'ready', title: 'Bring Your Things' });
