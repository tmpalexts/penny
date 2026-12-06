/*
 * Penny Clippi Friends — minimal browser sandbox used to evaluate duck.ai's
 * proof-of-work challenge script outside a real browser.
 *
 * The Python side injects two placeholders before execution:
 *   __UA_JSON__         -> JSON string, the exact User-Agent we send over HTTP
 *   __HTML_LOOKUP_JSON__-> JSON object mapping raw HTML snippets found in the
 *                          challenge source to normalized html + element count
 *
 * Design goals: never throw on unknown property/method access, and behave
 * like a regular desktop browser for the handful of APIs the challenge
 * actually fingerprints.
 */

var __UA = __UA_JSON__;
var __HTML_LOOKUP = __HTML_LOOKUP_JSON__;
var __FE_TAG = __FE_TAG_JSON__;
var __FE_SHA = __FE_SHA_JSON__;

/* ------------------------------------------------------------------ */
/* universal "ghost" object: any property yields a callable ghost, so  */
/* probing code never hits a TypeError.                                */
/* ------------------------------------------------------------------ */
function __ghost(name, props) {
  var target = {};
  if (props) {
    for (var k in props) target[k] = props[k];
  }
  return new Proxy(target, {
    get: function (t, k) {
      if (k in t) return t[k];
      if (k === Symbol.toPrimitive) return function () { return ''; };
      if (k === Symbol.iterator) return undefined;
      if (k === Symbol.toStringTag) return undefined;
      if (k === 'then' || k === 'catch' || k === 'finally') return undefined;
      if (k === 'constructor') return Object;
      if (k === 'toString' || k === 'valueOf') {
        return function () { return '[object ' + name + ']'; };
      }
      if (k === 'length' || k === 'childElementCount') return 0;
      if (k === 'offsetWidth' || k === 'clientWidth' || k === 'scrollWidth') return 17;
      if (k === 'offsetHeight' || k === 'clientHeight' || k === 'scrollHeight') return 35;
      if (k === 'nodeType') return 1;
      if (k === 'tagName' || k === 'nodeName') return 'DIV';
      if (k === 'innerHTML' || k === 'outerHTML' || k === 'textContent' ||
          k === 'innerText' || k === 'value' || k === 'srcdoc') return '';
      if (k === 'children' || k === 'childNodes' || k === 'classList') return [];
      if (typeof k === 'string' &&
          (k.indexOf('get') === 0 || k.indexOf('query') === 0 || k.indexOf('find') === 0)) {
        return function (arg) {
          if (k === 'querySelectorAll' || k === 'getElementsByTagName' ||
              k === 'getElementsByClassName') return [];
          return null;
        };
      }
      return function () { return __ghost(name + '.' + String(k)); };
    },
    has: function (t, k) { return k in t; },
    set: function (t, k, v) { t[k] = v; return true; }
  });
}

/* ------------------------------------------------------------------ */
/* HTML elements with innerHTML bookkeeping                           */
/* ------------------------------------------------------------------ */
function __countTags(html) {
  var m = String(html).match(/<[a-zA-Z][a-zA-Z0-9-]*(?=[\s/>])/g);
  return m ? m.length : 0;
}

function __element(tag, overrides) {
  var state = { html: '', qsa: 0, srcdoc: '', attrs: {}, tags: {} };
  var upper = String(tag || 'div').toUpperCase();
  function dummyChildren(n, tagName) {
    var a = [];
    for (var i = 0; i < n; i++) a.push(__element(tagName || 'div'));
    return a;
  }
  var el = {
    tagName: upper,
    nodeName: upper,
    nodeType: 1,
    children: [],
    childNodes: [],
    classList: [],
    style: {},
    dataset: {},
    offsetWidth: 17,
    offsetHeight: 35,
    clientWidth: 17,
    clientHeight: 35,
    scrollWidth: 17,
    scrollHeight: 19,
    childElementCount: 0,
    setAttribute: function (n, v) { state.attrs[n] = String(v); },
    removeAttribute: function (n) { delete state.attrs[n]; },
    getAttribute: function (n) {
      if (n === 'srcdoc') return state.srcdoc;
      if (n in state.attrs) return state.attrs[n];
      return null;
    },
    hasAttribute: function (n) { return (n in state.attrs) || n === 'srcdoc'; },
    appendChild: function (c) {
      if (c) { this.children.push(c); this.childNodes.push(c);
               this.childElementCount = this.children.length; }
      return c;
    },
    removeChild: function (c) { return c; },
    addEventListener: function () {},
    removeEventListener: function () {},
    getBoundingClientRect: function () {
      return { x: 0, y: 0, width: 17, height: 35, top: 0, right: 17,
               bottom: 35, left: 0 };
    },
    querySelector: function (sel) {
      var all = this.querySelectorAll(sel);
      return all.length ? all[0] : null;
    },
    querySelectorAll: function (sel) {
      if (sel === '*') return dummyChildren(state.qsa, 'div');
      if (typeof sel !== 'string') return [];
      var simple = sel.match(/^[a-zA-Z][a-zA-Z0-9-]*$/);
      if (!simple) return [];
      var tagName = simple[0].toUpperCase();
      return dummyChildren(state.tags[tagName] || 0, tagName);
    },
    getElementsByTagName: function (name) {
      var tagName = String(name || '*').toUpperCase();
      return tagName === '*' ? dummyChildren(state.qsa, 'div') :
                              dummyChildren(state.tags[tagName] || 0, tagName);
    },
    cloneNode: function () { return __element(tag); }
  };
  if (overrides) for (var k in overrides) el[k] = overrides[k];

  Object.defineProperty(el, 'innerHTML', {
    get: function () { return state.html; },
    set: function (v) {
      var raw = String(v);
      var entry = __HTML_LOOKUP && __HTML_LOOKUP[raw];
      if (entry) {
        state.html = String(entry.html);
        state.qsa = entry.count | 0;
      } else {
        state.html = raw;
        state.qsa = __countTags(raw);
      }
      state.tags = {};
      var tags = state.html.match(/<\s*[a-zA-Z][a-zA-Z0-9-]*/g) || [];
      for (var i = 0; i < tags.length; i++) {
        var tn = tags[i].replace(/<\s*/, '').toUpperCase();
        state.tags[tn] = (state.tags[tn] || 0) + 1;
      }
      state.children = dummyChildren(Math.min(state.qsa, 64), 'div');
      state.childNodes = state.children.slice();
      state.childElementCount = state.children.length;
    },
    enumerable: true,
    configurable: true
  });
  Object.defineProperty(el, 'outerHTML', {
    get: function () { return '<' + String(tag).toLowerCase() + '>' + state.html +
                             '</' + String(tag).toLowerCase() + '>'; },
    enumerable: true
  });
  Object.defineProperty(el, 'textContent', {
    get: function () { return state.html.replace(/<[^>]*>/g, ''); },
    set: function (v) { state.html = String(v); },
    enumerable: true,
    configurable: true
  });
  Object.defineProperty(el, 'srcdoc', {
    get: function () { return state.srcdoc; },
    set: function (v) { state.srcdoc = String(v); },
    enumerable: true
  });
  return el;
}

/* ------------------------------------------------------------------ */
/* computed style: la sonda legge display:inline-block dopo averlo     */
/* impostato; gli altri valori restano quelli del browser.             */
/* ------------------------------------------------------------------ */
function __computedStyle(el) {
  return __ghost('style', {
    getPropertyValue: function (prop) {
      if (el && el.style) {
        var direct = el.style[prop];
        if (direct !== undefined && direct !== null && direct !== '') {
          return String(direct);
        }
      }
      return prop === 'display' ? 'inline-block' : '';
    }
  });
}

/* ------------------------------------------------------------------ */
/* the sandboxed iframe document (exposes a CSP meta tag)              */
/* ------------------------------------------------------------------ */
var __CSP = "default-src 'none'; script-src 'unsafe-inline';";
var __cspMeta = __element('meta', {
  getAttribute: function (a) { return a === 'content' ? __CSP : null; },
  hasAttribute: function (a) { return a === 'content'; }
});

var __iframeDoc = __ghost('iframeDocument', {
  querySelector: function (sel) {
    if (typeof sel === 'string' && (sel.indexOf('Content-Security-Policy') !== -1 || sel === 'meta')) {
      return __cspMeta;
    }
    return null;
  },
  querySelectorAll: function (sel) {
    if (typeof sel === 'string' && (sel.indexOf('Content-Security-Policy') !== -1 || sel === 'meta')) {
      return [__cspMeta];
    }
    return [];
  },
  getElementsByTagName: function (t) {
    return (t && t.toLowerCase() === 'meta') ? [__cspMeta] : [];
  },
  createElement: function (t) { return __element(t || 'div'); },
  body: __element('body'),
  head: __ghost('iframeHead', { appendChild: function () {}, removeChild: function () {} }),
  documentElement: __ghost('iframeRoot'),
  cookie: '',
  readyState: 'complete'
});

var __iframeWindow = __ghost('iframeWindow', {
  document: __iframeDoc,
  // In un browser reale window.get non esiste: la sonda verifica proprio
  // l'assenza di proprietà esotiche sull'iframe.
  get: undefined,
  Error: { toString: function () { return 'function Error() { [native code] }'; } }
});
__iframeWindow.self = __iframeWindow;
__iframeWindow.window = __iframeWindow;
var __iframeEl = __ghost('iframeElement', {
  contentDocument: __iframeDoc,
  contentWindow: __iframeWindow,
  document: __iframeDoc,
  getAttribute: function (a) {
    if (a === 'sandbox') return 'allow-scripts allow-same-origin';
    if (a === 'srcdoc') return '';
    if (a === 'id') return 'jsa';
    return null;
  },
  hasAttribute: function (a) { return (a === 'sandbox') || (a === 'id'); },
  setAttribute: function () {},
  tagName: 'IFRAME',
  nodeName: 'IFRAME',
  id: 'jsa'
});

/* ------------------------------------------------------------------ */
/* document                                                            */
/* ------------------------------------------------------------------ */
var document = __ghost('document', {
  querySelector: function (sel) {
    if (sel === '#jsa') return __iframeEl;
    if (typeof sel === 'string' && sel.indexOf('Content-Security-Policy') !== -1) return __cspMeta;
    return null;
  },
  querySelectorAll: function (sel) {
    if (sel === '#jsa') return [__iframeEl];
    if (typeof sel === 'string' && sel.indexOf('Content-Security-Policy') !== -1) return [__cspMeta];
    return [];
  },
  getElementById: function (id) { return id === 'jsa' ? __iframeEl : null; },
  getElementsByTagName: function (t) {
    return (t && t.toLowerCase() === 'iframe') ? [__iframeEl] : [];
  },
  getElementsByClassName: function () { return []; },
  createElement: function (t) {
    var el = __element(t || 'div');
    if (t && t.toLowerCase() === 'iframe') {
      el.contentDocument = __iframeDoc;
      el.contentWindow = __iframeWindow;
    }
    return el;
  },
  createTextNode: function (t) {
    return { nodeType: 3, nodeValue: String(t || ''), textContent: String(t || '') };
  },
  body: __ghost('body', {
    appendChild: function () {},
    removeChild: function () {},
    querySelector: function (s) { return s === '#jsa' ? __iframeEl : null; },
    querySelectorAll: function (s) { return s === '#jsa' ? [__iframeEl] : []; }
  }),
  head: __ghost('head', { appendChild: function () {}, removeChild: function () {} }),
  documentElement: __ghost('root'),
  cookie: '',
  readyState: 'complete',
  title: '',
  addEventListener: function () {},
  removeEventListener: function () {}
});

/* ------------------------------------------------------------------ */
/* window                                                              */
/* ------------------------------------------------------------------ */
var window = __ghost('window', {
  document: document,
  __DDG_BE_VERSION__: __FE_TAG,
  __DDG_FE_CHAT_HASH__: __FE_SHA,
  navigator: __ghost('navigator', {
    userAgent: __UA,
    webdriver: false,
    language: 'it-IT',
    languages: ['it-IT', 'it', 'en-US', 'en'],
    platform: 'Linux x86_64',
    vendor: 'Google Inc.',
    appVersion: __UA.replace('Mozilla/', ''),
    cookieEnabled: true,
    onLine: true,
    hardwareConcurrency: 8,
    deviceMemory: 8
  }),
  innerWidth: 1920,
  innerHeight: 1080,
  outerWidth: 1920,
  outerHeight: 1080,
  devicePixelRatio: 1,
  screen: __ghost('screen', {
    width: 1920, height: 1080, availWidth: 1920, availHeight: 1040,
    colorDepth: 24, pixelDepth: 24
  }),
  location: __ghost('location', {
    href: 'https://duck.ai/',
    origin: 'https://duck.ai',
    host: 'duck.ai',
    hostname: 'duck.ai',
    protocol: 'https:',
    pathname: '/',
    search: '',
    hash: '',
    port: ''
  }),
  performance: __ghost('performance', {
    now: function () { return 123.4; },
    timeOrigin: 1700000000000
  }),
  history: __ghost('history', { length: 1, state: null }),
  localStorage: __ghost('localStorage', {
    getItem: function () { return null; }, setItem: function () {},
    removeItem: function () {}, clear: function () {}, length: 0, key: function () { return null; }
  }),
  sessionStorage: __ghost('sessionStorage', {
    getItem: function () { return null; }, setItem: function () {},
    removeItem: function () {}, clear: function () {}, length: 0, key: function () { return null; }
  }),
  addEventListener: function () {},
  removeEventListener: function () {},
  dispatchEvent: function () { return true; },
  getComputedStyle: function (el) { return __computedStyle(el); },
  Error: Error,
  setTimeout: function (fn) { try { if (typeof fn === 'function') fn(); } catch (e) {} return 0; },
  clearTimeout: function () {},
  setInterval: function () { return 0; },
  clearInterval: function () {},
  requestAnimationFrame: function (fn) { try { if (typeof fn === 'function') fn(0); } catch (e) {} return 0; },
  cancelAnimationFrame: function () {},
  matchMedia: function () {
    return __ghost('mq', {
      matches: false, media: '',
      addListener: function () {}, removeListener: function () {},
      addEventListener: function () {}, removeEventListener: function () {}
    });
  },
  alert: function () {}, confirm: function () { return true; }, prompt: function () { return ''; },
  open: function () { return null; }, close: function () {}, focus: function () {}, blur: function () {}
});
window.window = window;
window.self = window;
// La sfida gira dentro un iframe del sito: la pagina ospite espone il
// documento con #jsa e i due identificativi del frontend.
var __topWindow = __ghost('topWindow', {
  document: document,
  __DDG_BE_VERSION__: __FE_TAG,
  __DDG_FE_CHAT_HASH__: __FE_SHA
});
window.top = __topWindow;
window.parent = __topWindow;
window.globalThis = window;
__iframeWindow.top = __topWindow;
__iframeWindow.parent = __topWindow;
try {
  Object.defineProperty(window, Symbol.toStringTag, {
    get: function () { return 'Window'; }, configurable: true
  });
} catch (e) { /* alcuni engine non consentono il ridefinire il tag */ }

/* free identifiers some scripts expect */
var top = window.top, self = window, parent = window.parent;
var navigator = window.navigator;
var location = window.location;
var screen = window.screen;
var performance = window.performance;
var history = window.history;
var localStorage = window.localStorage;
var sessionStorage = window.sessionStorage;
function getComputedStyle(el) { return __computedStyle(el); }
function addEventListener() {}
function removeEventListener() {}

/* ------------------------------------------------------------------ */
/* atob / btoa (alcuni controlli li verificano o li usano)             */
/* ------------------------------------------------------------------ */
var __B64 = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/=';
function atob(value) {
  var s = String(value).replace(/[\s=]+$/, '');
  var out = '', bits = 0, val = 0;
  for (var i = 0; i < s.length; i++) {
    var idx = __B64.indexOf(s.charAt(i));
    if (idx < 0) continue;
    val = (val << 6) | idx; bits += 6;
    if (bits >= 8) { bits -= 8; out += String.fromCharCode((val >> bits) & 255); }
  }
  return out;
}
function btoa(value) {
  var s = String(value), out = '';
  for (var i = 0; i < s.length; i += 3) {
    var a = s.charCodeAt(i), b = i + 1 < s.length ? s.charCodeAt(i + 1) : 0;
    var c = i + 2 < s.length ? s.charCodeAt(i + 2) : 0;
    out += __B64.charAt(a >> 2);
    out += __B64.charAt(((a & 3) << 4) | (b >> 4));
    out += i + 1 < s.length ? __B64.charAt(((b & 15) << 2) | (c >> 6)) : '=';
    out += i + 2 < s.length ? __B64.charAt(c & 63) : '=';
  }
  return out;
}

/* ------------------------------------------------------------------ */
/* constructors / fetch                                                */
/* ------------------------------------------------------------------ */
function __klass(name) {
  var c = function () {};
  c.prototype = __ghost(name + '.prototype');
  return c;
}
var HTMLElement = __klass('HTMLElement');
var HTMLDivElement = __klass('HTMLDivElement');
var HTMLIFrameElement = __klass('HTMLIFrameElement');
var HTMLDocument = __klass('HTMLDocument');
var Document = __klass('Document');
var Element = __klass('Element');
var Node = __klass('Node');
var Window = __klass('Window');
var Event = __klass('Event');
var MouseEvent = __klass('MouseEvent');
var KeyboardEvent = __klass('KeyboardEvent');
var TouchEvent = __klass('TouchEvent');
var XMLHttpRequest = __klass('XMLHttpRequest');
var WebSocket = __klass('WebSocket');
var Image = __klass('Image');
var FormData = __klass('FormData');
var Blob = __klass('Blob');
var File = __klass('File');
var FileReader = __klass('FileReader');
var URL = __klass('URL');
var URLSearchParams = __klass('URLSearchParams');
var Headers = __klass('Headers');
var Request = __klass('Request');
var Response = __klass('Response');
function fetch() {
  return Promise.resolve(__ghost('response', {
    ok: true, status: 200,
    json: function () { return Promise.resolve({}); },
    text: function () { return Promise.resolve(''); }
  }));
}

/* result slots used by embedded JS engines (Node uses the promise) */
var __R = null, __E = null;
