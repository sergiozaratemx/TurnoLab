const mobileLab=!['localhost','127.0.0.1','[::1]'].includes(location.hostname);
if(mobileLab){
  document.getElementById('google-access').hidden=true;
  const divider=document.querySelector('.divider');
  divider.hidden=true;
  const info=document.getElementById('google-note');
  info.hidden=false;
  info.textContent='En esta prueba Wi-Fi usa correo y contraseña. Google está disponible en la computadora.';
  if(location.protocol==='https:'){
    info.textContent='Usa correo y contraseña. Esta liga aún no está autorizada para Google.';
    fetch('/api/google/status').then(r=>r.json()).then(data=>{
      if(data.google){
        if(data.personal){
          document.getElementById("join").hidden=true;
          banner.textContent='Dental Sonrisa · Prueba personal con correo real. No ingreses datos médicos.';
          document.querySelectorAll('#auth label,#auth-submit,#auth-mode').forEach(el=>el.hidden=true);
          document.getElementById('auth-intro').textContent='Usa la cuenta de Google autorizada para recibir tus avisos.';
        }
        document.getElementById('google-access').hidden=false;
        divider.hidden=!!data.personal;
        info.hidden=true;
      }
    }).catch(()=>{});
  }
  const banner=document.createElement('div');
  banner.textContent='Usa datos de prueba. Evita incluir información médica.';
  banner.style.cssText='background:#fff1c4;color:#433514;padding:10px;text-align:center;font-size:14px';
  document.querySelector('.auth-box').append(banner);
}
const route = location.pathname.split('/')[1];
const scopeQuery = route ? '?ruta=' + encodeURIComponent(route) : '';
if (route) {
  document.body.classList.add('clinic');
  document.querySelector('.brand').href = '/' + route;

}
const $ = id => document.getElementById(id);
$('copyright-year').textContent=new Date().getFullYear();
const ui = Object.fromEntries(['lab', 'day', 'hours', 'slots', 'count', 'selection', 'receipt', 'auth', 'name', 'email',
  'password', 'logout', 'action', 'submit', 'agenda', 'reservas', 'title', 'subtitle', 'feedback'].map(id => [id, $(id)]));
const names = { ocupado: 'Bloqueado', disponible: 'Disponible', reservado: 'Reservado', bloqueado: 'Bloqueado', vencido: 'Finalizado' };
const longDate = new Intl.DateTimeFormat('es-MX', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
const monthDate = new Intl.DateTimeFormat('es-MX', { month: 'long', year: 'numeric' });
let account = null;
let spaces = [];
let screen = 'agenda';
let createMode = false;
let activeSlot = null;
let scheduleRequest;
let displayMonth;
let calendarRequest;
let setupStep = 0;
let preparedLogo = '';

function localDate(offset = 0) {
  const value = new Date();
  value.setDate(value.getDate() + offset);
  return [value.getFullYear(), value.getMonth() + 1, value.getDate()].map(part => String(part).padStart(2, '0')).join('-');
}

function say(message = '', tone = 'info') {
  ui.feedback.textContent = message;
  ui.feedback.dataset.tone = tone;
}

async function request(path, method = 'GET', payload, signal) {
  const options = { method, signal };
  if (payload !== undefined) {
    options.headers = { 'Content-Type': 'application/json' };
    options.body = JSON.stringify(payload);
  }
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) {
    if (response.status === 401 && account) {
      account = null;
      showScreen('agenda');
    }
    throw new Error(data.mensaje || 'No se pudo completar la solicitud.');
  }
  return data;
}

function scheduleFilters() {
  return { laboratorio: agendaId(), fecha: ui.day.value, servicio: $("service").value };
}

async function loadSpaces(preferred = ui.lab.value) {
  spaces = await request('/api/laboratorios'+scopeQuery);
  populateSpaces(preferred);
}

function populateSpaces(preferred = ui.lab.value) {
  const visible = spaces.filter(space => screen === 'admin' ? space.gestion : !space.clinica);
  ui.lab.replaceChildren(...visible.map(space => new Option(space.nombre, space.id)));
  if (visible.some(space => space.id === preferred)) ui.lab.value = preferred;
  displayRules();
}

function updateProfile() {
  const site = spaces.find(space => space.id === ui.lab.value);
  $('space-profile').hidden = !site?.direccion;
  $('space-purpose').textContent = site?.proposito || '';
  $('space-address').textContent = site?.direccion || '';
  const logo = $('space-logo');
  logo.hidden = !site?.logo;
  logo.replaceChildren();
  if (site?.logo) logo.append(logoImage(site.logo, 54, ''));
}

function logoImage(src, size, alt) {
  const image = document.createElement('img');
  Object.assign(image, { src, alt, width: size, height: size });
  return image;
}

function monthOffset(amount) {
  const start = new Date(`${displayMonth}-01T12:00:00`);
  start.setMonth(start.getMonth() + amount);
  return `${start.getFullYear()}-${String(start.getMonth() + 1).padStart(2, '0')}`;
}

async function renderCalendar(preferredFocus = '') {
  calendarRequest?.abort();
  const controller = new AbortController();
  calendarRequest = controller;
  const month = displayMonth;
  const grid = $('calendar');
  const start = new Date(`${month}-01T12:00:00`);
  $('month-title').textContent = monthDate.format(start);
  $('previous-month').disabled = month <= ui.day.min.slice(0, 7);
  $('next-month').disabled = month >= ui.day.max.slice(0, 7);
  $('calendar-status').textContent = '';
  if (!ui.lab.value) return;
  try {
    const query = new URLSearchParams({ laboratorio: agendaId(), servicio: $("service").value, mes: month });
    const data = await request(`/api/calendario?${query}`, 'GET', undefined, controller.signal);
    if (controller.signal.aborted) return;
    const focused = grid.contains(document.activeElement) ? document.activeElement.dataset.date : '';
    const cells = Array.from({ length: (start.getDay() + 6) % 7 }, () => document.createElement('span'));
    const count = new Date(start.getFullYear(), start.getMonth() + 1, 0).getDate();
    for (let day = 1; day <= count; day++) {
      const key = `${month}-${String(day).padStart(2, '0')}`;
      const cell = document.createElement('button');
      const available = data[key];
      const selected = key === ui.day.value;
      cell.type = 'button';
      cell.dataset.date = key;
      cell.disabled = available === undefined;
      cell.setAttribute('aria-pressed', String(selected));
      cell.tabIndex = selected ? 0 : -1;
      const label = document.createElement('strong');
      label.textContent = day;
      const countLabel = document.createElement('small');
      countLabel.textContent = available === undefined ? '' : available ? `${available} libres` : 'Sin cupo';
      cell.setAttribute('aria-label', `${longDate.format(new Date(`${key}T12:00:00`))}${countLabel.textContent ? `, ${countLabel.textContent}` : ''}`);
      cell.append(label, countLabel);
      cell.addEventListener('click', () => { ui.day.value = key; changedFilters(key); });
      cells.push(cell);
    }
    grid.replaceChildren(...cells);
    const fallback = grid.querySelector('button:not(:disabled)');
    if (fallback && !grid.querySelector('button[tabindex="0"]')) fallback.tabIndex = 0;
    const focusDay = preferredFocus || focused;
    if (focusDay) grid.querySelector(`[data-date="${focusDay}"]`)?.focus();
  } catch (error) {
    if (!controller.signal.aborted) {
      grid.replaceChildren();
      $('calendar-status').textContent = error.message;
    }
  }
}

function changedFilters(focusDay = '') {
  say();
  ui.receipt.hidden = true;
  if (ui.day.checkValidity()) displayMonth = ui.day.value.slice(0, 7);
  refresh(focusDay);
}

function stepMonth(amount) {
  displayMonth = monthOffset(amount);
  $('calendar').replaceChildren();
  renderCalendar();
}

$('previous-month').addEventListener('click', () => stepMonth(-1));
$('next-month').addEventListener('click', () => stepMonth(1));
$('calendar').addEventListener('keydown', event => {
  const offsets = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -7, ArrowDown: 7 };
  if (!(event.key in offsets) || !event.target.dataset.date) return;
  event.preventDefault();
  const cells = [...$('calendar').querySelectorAll('button')];
  const candidate = cells[cells.indexOf(event.target) + offsets[event.key]];
  if (candidate && !candidate.disabled) {
    event.target.tabIndex = -1;
    candidate.tabIndex = 0;
    candidate.focus();
  }
});

async function loadAdminDay(day) {
  const list = $('admin-list');
  list.textContent = 'Consultando agenda…';
  try {
    const data = await request(`/api/admin/agenda?${new URLSearchParams({ fecha: day })}`);
    if (ui.day.value !== day || screen !== 'admin') return;
    list.replaceChildren(...data.map(({ id, nombre, horarios }) => {
      const section = document.createElement('section');
      section.className = 'admin-space';
      const title = document.createElement('h3');
      title.textContent = nombre;
      const items = document.createElement('ul');
      for (const slot of horarios) {
        const item = document.createElement('li');
        item.textContent = `${slot.hora} · ${names[slot.estado]}${slot.folio ? ` · ${slot.titular} (${slot.folio})` : ''}`;
        if (slot.minutos) item.append(' · ' + (slot.servicio || '') + ' ' + slot.minutos + ' min');
        if (slot.estado === 'bloqueado' && day + 'T' + slot.hora > localDate() + 'T' + new Date().toTimeString().slice(0,5)) {
          const reopen = document.createElement('button');
          reopen.className = 'text-button';
          reopen.textContent = 'Reabrir';
          reopen.onclick = async () => {
            try {
              await request('/api/bloqueos','POST',{laboratorio:id,fecha:day,hora:slot.hora,bloqueado:false});
              refresh();
            } catch(error) { say(error.message,'error'); }
          };
          item.append(reopen);
        }
        items.append(item);
      }
      section.append(title, items);
      return section;
    }));
  } catch (error) {
    if (ui.day.value === day && screen === 'admin') list.textContent = error.message;
  }
}

function updateSelection() {
  $('cost').textContent = $('service').selectedOptions[0]?.textContent || '—';
  $('summary-lab').textContent = spaces.find(x=>x.id===agendaId())?.nombre || '—';
  $('summary-hour').textContent = activeSlot?.hora || 'Selecciona un turno';
  ui.submit.disabled = !activeSlot || !account || (screen==='admin' && currentSpace()?.equipo);
  ui.submit.textContent = screen === 'admin'
    ? activeSlot?.estado === 'bloqueado' ? 'Reabrir turno' : 'Bloquear turno'
    : 'Confirmar reserva';
}

function renderSlot(slot) {
  const label = document.createElement('label');
  label.className = `slot ${slot.estado}`;
  const input = document.createElement('input');
  const canReopen = screen === 'admin' && slot.estado === 'bloqueado';
  Object.assign(input, { type: 'radio', name: 'turno', value: slot.hora, disabled: !slot.disponible && !canReopen });
  const time = document.createElement('strong');
  time.textContent = slot.hora;
  const state = document.createElement('span');
  state.textContent = names[slot.estado];
  input.addEventListener('change', () => {
    activeSlot = slot;
    ui.receipt.hidden = true;
    updateSelection();
  });
  label.append(input, time, state);
  return label;
}

async function refresh(focusDay = '') {
  scheduleRequest?.abort();
  const controller = new AbortController();
  scheduleRequest = controller;
  activeSlot = null;
  ui.hours.disabled = true;
  ui.slots.replaceChildren();
  ui.count.textContent = '';
  updateSelection();
  updateProfile();
  renderCalendar(focusDay);
  if (screen === 'admin' && ui.day.checkValidity()) loadAdminDay(ui.day.value);
  $('date-label').textContent = ui.day.checkValidity() ? longDate.format(new Date(`${ui.day.value}T12:00:00`)) : 'Horarios';
  if (!ui.lab.value || !ui.day.checkValidity()) {
    $('agenda-status').textContent = 'Selecciona un laboratorio y una fecha válida.';
    return;
  }
  $('agenda-status').textContent = 'Consultando horarios…';
  try {
    const result = await request(`/api/horarios?${new URLSearchParams(scheduleFilters())}`, 'GET', undefined, controller.signal);
    if (controller.signal.aborted) return;
    ui.slots.replaceChildren(...result.map(renderSlot));
    ui.hours.disabled = false;
    if (pending && screen==='agenda') {
      const input = [...ui.slots.querySelectorAll('input')].find(el=>el.value===pending.time && !el.disabled);
      if (input && pending.id===ui.lab.value && pending.day===ui.day.value && pending.service===$('service').value) input.click();
      else say('Ese horario cambió. Elige otro para continuar.','error');
      pending=null;
    }
    const count = result.filter(slot => slot.disponible).length;
    ui.count.textContent = count === 1 ? '1 turno libre' : `${count} turnos libres`;
    $('agenda-status').textContent = screen==='admin' && currentSpace()?.equipo
      ? 'Disponibilidad conjunta. Elige al profesional en Espacio para gestionar sus turnos.'
      : count ? '' : 'Prueba con otra fecha o profesional.';
  } catch (error) {
    if (!controller.signal.aborted) $('agenda-status').textContent = error.message;
  }
}

function renderBooking(item) {
  const row = document.createElement('article');
  row.className = 'booking';
  const detail = document.createElement('div');
  const title = document.createElement('h3');
  title.textContent = item.laboratorio;
  const data = document.createElement('p');
  data.textContent = `${item.folio} · ${longDate.format(new Date(`${item.fecha}T12:00:00`))} · ${item.hora} · ${item.servicio} · ${item.minutos} min · ${money(item.centavos)}`;
  detail.append(title, data);
  const state = document.createElement('span');
  state.className = `booking-state ${item.estado}`;
  state.textContent = item.estado === 'cancelada' ? 'Cancelada' : 'Confirmada';
  row.append(detail, state);
  if (item.estrellas) detail.append('Tu calificación · '+item.estrellas+' de 5');
  if (item.calificable) {
    const form = document.createElement('form');
    form.className = 'vote';
    const select = document.createElement('select');
    select.setAttribute('aria-label','Calificación para '+item.laboratorio);
    select.required = true;
    select.add(new Option('Tu experiencia',''));
    for(let i=5;i>=1;i--) select.add(new Option('★'.repeat(i)+' · '+i+' de 5',i));
    const submit = document.createElement('button');
    submit.textContent='Calificar';
    submit.className='outline';
    form.append(select,submit);
    form.onsubmit=async e=>{
      e.preventDefault();
      submit.disabled=true;
      try {
        await request('/api/calificaciones','POST',{folio:item.folio,estrellas:Number(select.value)});
        await loadSpaces();
        await loadBookings();
      } catch(error) {say(error.message,'error');submit.disabled=false;}
    };
    detail.append(form);
  }
  if (item.cancelable) {
    const button = document.createElement('button');
    button.className = 'outline';
    button.textContent = 'Cancelar reserva';
    button.setAttribute('aria-label', `Cancelar reserva ${item.folio}`);
    button.addEventListener('click', async () => {
      if (!confirm(`¿Cancelar la reserva ${item.folio}? El horario quedará libre.`)) return;
      button.disabled = true;
      try {
        const result = await request(`/api/reservas/${item.folio}`, 'DELETE');
        say(result.mensaje, 'success');
        await loadBookings();
      } catch (error) {
        say(error.message, 'error');
        button.disabled = false;
      }
    });
    const actions = document.createElement('div');
    actions.className = 'booking-actions';
    const pdf = document.createElement('a');
    pdf.className = 'outline';
    pdf.href = `/api/reservas/${item.folio}.pdf`;
    pdf.textContent = 'Descargar PDF';
    pdf.setAttribute('aria-label', `Descargar PDF ${item.folio}`);
    actions.append(pdf, button);
    row.append(actions);
  }
  return row;
}

async function loadBookings() {
  const list = $('booking-list');
  list.textContent = 'Consultando reservas…';
  try {
    const items = await request('/api/reservas'+scopeQuery);
    if (!items.length) list.textContent = 'Tu primera reserva aparecerá aquí.';
    else list.replaceChildren(...items.map(renderBooking));
  } catch (error) {
    list.textContent = error.message;
  }
}

const nav = document.querySelector('nav');

function renderDirectory() {
  const normalize = s=>s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'');
  const term = normalize($('query').value.trim());
  const list = $('locations');
  list.replaceChildren();
  for (const space of spaces.filter(x=>!x.clinica).sort((a,b)=>Number(a.id.startsWith('espacio-'))*-1+Number(b.id.startsWith('espacio-')))) {
    if (!normalize([space.nombre,space.direccion,space.proposito,...space.servicios.map(s=>s.nombre)].join(' ')).includes(term)) continue;
    const button = document.createElement('button');
    const title = document.createElement('strong');
    title.textContent=space.nombre;
    const detail=document.createElement('span');
    detail.textContent=[space.proposito,space.direccion].filter(Boolean).join(' · ');
    if(space.logo) button.append(logoImage(space.logo,44,''));
    button.append(title,detail);
    button.onclick=()=>{populateSpaces(space.id);showScreen('agenda');};
    list.append(button);
  }
  if (!list.children.length) list.textContent='No encontramos espacios con ese nombre. Prueba con otra búsqueda.';
}
$('query').oninput=renderDirectory;
$('nav-inicio').onclick=()=>showScreen('inicio');
document.querySelectorAll('[data-go]').forEach(b=>b.onclick=()=>showScreen(b.dataset.go));
let offset=1, pending=null, previewRequest, setupIntent=false;
function menu(open=false){
  $('public-links').classList.toggle('expanded',open);
  $('menu-toggle').setAttribute('aria-expanded',String(open));
}
$('menu-toggle').onclick=()=>menu(!$('public-links').classList.contains('expanded'));
$('public-links').onclick=()=>menu();
document.addEventListener('keydown',e=>{if(e.key==='Escape')menu();});
$('new-practice').onclick=()=>{setupIntent=true;openAccess(true);};
function drawClock(){
  const c=$('clock-art'),ctx=c.getContext('2d');
  ctx.setTransform(2,0,0,2,560,500);
  const tau=Math.PI*2;
  const color=ctx.createLinearGradient(-170,-120,180,140);
  const palette=getComputedStyle(document.documentElement);
  ['--mint','--aqua','--blue'].forEach((token,i)=>color.addColorStop(i/2,palette.getPropertyValue(token).trim()));
  ctx.clearRect(-280,-250,560,500);
  ctx.fillStyle=color;
  for(let i=0;i<65;i++){
    const r=76+i*2.85;
    for(let k=0;k<224;k++){
      const a=k*tau/224+i*.0016;
      const wave=Math.sin(a*3+i*.08)*Math.cos(a*2-i*.045);
      const radius=r+wave*(i*.46);
      ctx.globalAlpha=(.48+.4*Math.sin(i*.17+a*4))*Math.sin(i*Math.PI/65);
      ctx.beginPath();ctx.arc(Math.cos(a)*radius,Math.sin(a)*radius,1.45+wave*.65,0,tau);ctx.fill();
    }
  }
  ctx.globalAlpha=1;ctx.strokeStyle=color;
  for(let i=0;i<60;i++){
    const a=i*tau/60,r=i%5?171:157;
    ctx.lineWidth=i%5?1.6:4;ctx.beginPath();ctx.moveTo(Math.cos(a)*r,Math.sin(a)*r);ctx.lineTo(Math.cos(a)*180,Math.sin(a)*180);ctx.stroke();
  }
  ctx.lineCap='round';ctx.lineJoin='round';ctx.lineWidth=11;
  ctx.beginPath();ctx.moveTo(-72,-46);ctx.lineTo(0,0);ctx.lineTo(97,-78);ctx.stroke();
  ctx.beginPath();ctx.arc(0,0,11,0,tau);ctx.fill();
}
const theme=$('theme');
theme.value=initialMode;
if (!theme.value) theme.value='auto';
function updateTheme(){
  applyTheme(theme.value);
  $('theme-label').textContent=theme.selectedOptions[0].textContent;
  theme.title='Tema · '+$('theme-label').textContent;
  drawClock();
}
theme.onchange=()=>{
  try {localStorage.setItem('turnolab.theme',theme.value);}catch{}
  updateTheme();
};
systemDark.addEventListener('change',()=>{if(theme.value==='auto')updateTheme();});
updateTheme();
function welcome() {
  setupIntent=false;
  pending=null;
  $('access').hidden=true;
  $('welcome').hidden=$('enter').hidden=false;
  $('place').replaceChildren(...spaces.filter(x=>!x.clinica).map(x=>new Option(x.nombre,x.id)));
  $('place').value=ui.lab.value;
  if (route && spaces[0]) {
    const site=spaces[0];
    $('welcome-title').textContent=site.nombre;
    $('welcome-text').textContent=[site.proposito,site.direccion].filter(Boolean).join(' · ') || 'Elige tu fecha y consulta los horarios disponibles.';
    if(site.logo) $('welcome-label').replaceChildren(logoImage(site.logo,62,site.nombre));
  }
  showServices();
}
function openAccess(create=false) {
  menu();
  $('welcome').hidden=$('enter').hidden=true;
  $('access').hidden=false;
  updateAuth(create);
  $('pending-time').hidden=!pending;
  if(pending) $('pending-time').textContent=[$('place').selectedOptions[0].textContent,longDate.format(new Date(pending.day+'T12:00:00')),pending.time].join(' · ');
  window.scrollTo(0,0);
  (create?ui.name:$('back-home')).focus({preventScroll:true});
}
$('back-home').onclick=()=>{say();welcome();$('enter').focus();};
$('enter').onclick=()=>openAccess();
$('join').onclick=()=>openAccess(true);
$('explore').onclick=()=>{$('place').focus({preventScroll:true});$('preview').scrollIntoView({block:'center'});};
function showServices(){
  const site=spaces.find(s=>s.id===$('place').value);
  $('treatment').replaceChildren(...(site?.servicios||[]).map(s=>new Option(s.nombre+' · '+s.minutos+' min · '+money(s.centavos),s.nombre)));
  drawDays();
}
function drawDays(){
  const start=Math.min(361,Math.max(0,offset-1));
  const date=new Date(localDate(offset)+'T12:00:00');
  $('period').textContent=monthDate.format(date);
  $('earlier').disabled=start===0;
  $('later').disabled=start===361;
  $('dates').replaceChildren();
  for(let i=start;i<start+5;i++){
    const d=new Date(localDate(i)+'T12:00:00'),button=document.createElement('button');
    button.textContent=d.toLocaleDateString('es-MX',{weekday:'short'}).replace('.','');
    button.setAttribute('aria-label',longDate.format(d));
    button.setAttribute('aria-pressed',String(i===offset));
    const number=document.createElement('strong');
    number.textContent=d.getDate();
    button.append(number);
    button.onclick=()=>{offset=i;drawDays();$('dates').querySelector('[aria-pressed=true]').focus({preventScroll:true});};
    $('dates').append(button);
  }
  previewTimes();
}
$('place').onchange=showServices;
$('treatment').onchange=previewTimes;
$('earlier').onclick=()=>{offset=Math.max(0,offset-5);drawDays();};
$('later').onclick=()=>{offset=Math.min(365,offset+5);drawDays();};
async function previewTimes(){
  previewRequest?.abort();
  const controller=previewRequest=new AbortController();
  const id=$('place').value,day=localDate(offset),service=$('treatment').value;
  const list=$('time-options'),status=$('open-times');
  list.replaceChildren();
  status.textContent='Consultando disponibilidad…';
  if(!id||!service){status.textContent='Sin servicios disponibles.';return;}
  try {
    const query=new URLSearchParams({laboratorio:id,fecha:day,servicio:service});
    const hours=await request('/api/horarios?'+query,'GET',undefined,controller.signal);
    if(controller.signal.aborted)return;
    const free=hours.filter(h=>h.disponible);
    status.textContent=free.length?'Horarios disponibles':'Sin horarios libres. Prueba otro día.';
    for(const {hora:time} of free){
      const b=document.createElement('button');
      b.textContent=time;
      b.onclick=()=>{pending={id,day,service,time};openAccess();};
      list.append(b);
    }
  }catch(e){if(!controller.signal.aborted)status.textContent=e.message;}
}
function showScreen(next) {
  scheduleRequest?.abort();
  calendarRequest?.abort();
  window.scrollTo(0,0);
  const guest=!account;
  applyColor(route?spaces[0]?.color:undefined);
  if (route && spaces[0]?.logo) $('emblem').replaceChildren(logoImage(spaces[0].logo,124,''));
  if (!guest && next==='inicio' && !route) nextVisit();
  if(next==='configurar') syncPalette('new');
  nav.hidden=guest;
  $('welcome').hidden=$('enter').hidden=$('access').hidden=true;
  document.body.classList.toggle('guest',guest);
  $('workspace').hidden=guest;
  ui.logout.hidden=guest;
  $('choices').hidden=true;
  $('directory').hidden=true;
  $('nav-inicio').hidden=Boolean(route);
  if (guest) {
    screen='acceso';
    for (const id of ['agenda','reservas','admin-summary','setup','clinic-logo']) $(id).hidden=true;
    if (route && spaces[0]) {
      $('greeting').textContent=spaces[0].nombre;
      $('lead').textContent=spaces[0].direccion;
    }
    ui.auth.hidden=false;
    ui.auth.reset();
    updateAuth(false);
    $('booking-list').replaceChildren();
    $('admin-list').replaceChildren();
    $('setup-form').reset();syncPalette('new');
    $('logo-preview').replaceChildren();
    $('logo-preview').hidden=true;
    preparedLogo='';
    picked='';
    ui.day.value=localDate(1);
    displayMonth=ui.day.value.slice(0,7);
    welcome();
    return;
  }
  if (!route && next==='buscar') request('/api/laboratorios').then(data=>{if(screen==='buscar'){spaces=data;renderDirectory();}}).catch(e=>say(e.message,'error'));

  if (route && !['agenda','reservas'].includes(next)) next='agenda';
  screen = next;
  const admin = account?.rol === 'administrador';
  const manages = Boolean(account) && spaces.some(space => space.gestion);
  for (const section of ['agenda', 'reservas', 'admin', 'configurar']) {
    const nav = $(`nav-${section}`);
    if (section === screen) nav.setAttribute('aria-current', 'page');
    else nav.removeAttribute('aria-current');
  }
  $('nav-admin').hidden = !manages;
  $('nav-inicio').toggleAttribute('aria-current',next==='inicio');
  $('nav-agenda').hidden=admin;
  $('nav-agenda').textContent=route ? 'Agenda' : 'Reservar';
  if(next==='buscar') $('nav-agenda').setAttribute('aria-current','page');
  $('nav-configurar').hidden = !account || Boolean(route);
  $('nav-reservas').hidden = !account || admin;
  ui.logout.hidden = !account;
  ui.agenda.hidden = !['admin','agenda'].includes(next);
  ui.reservas.hidden = next !== 'reservas';
  $('setup').hidden = next !== 'configurar';
  $('admin-summary').hidden = next !== 'admin';
  ui.auth.hidden = Boolean(account);
  ui.action.hidden = !account || (admin && next !== 'admin');
  ui.receipt.hidden = true;
  ui.title.textContent = { agenda: 'Agenda de turnos', reservas: 'Mis reservas', admin: 'Administración de turnos', configurar: 'Configura tu espacio' }[next];
  ui.subtitle.textContent = { agenda: 'Elige un espacio y consulta sus horarios.', reservas: 'Consulta tus folios o cancela un turno futuro.',
    admin: 'Consulta la agenda del día y gestiona los horarios de tus espacios.', configurar: 'Prepara una agenda para que tus usuarios puedan reservar.' }[next];
  if (route) {
    const site = spaces[0];
    document.title = site.nombre + ' · TurnoLab';
    ui.lab.closest('label').hidden = true;
    $('clinic-logo').hidden = !site.logo;
    if (site.logo) $('clinic-logo').src = site.logo;
    ui.title.textContent = next==='agenda' ? site.nombre : 'Mis reservas';
    ui.subtitle.textContent = [next==='agenda' ? site.proposito : site.nombre, site.direccion].filter(Boolean).join(' · ');
    $('schedule-title').textContent = 'Elige tu cita';
  }
  $('inspector-title').textContent = next === 'admin' ? 'Gestionar turno' : admin ? 'Consulta de horarios' : 'Tu reserva';
  $('action-user').textContent = account?.nombre || '';
  if (next==='inicio'||next==='buscar') {
    say();
    ui.title.textContent=next==='inicio' ? 'Hola, '+account.nombre.split(' ')[0] : 'Elige un espacio';
    ui.subtitle.textContent=next==='inicio' ? '¿Qué quieres hacer hoy?' : 'Selecciona un lugar para ver sus servicios y horarios.';
    $('choices').hidden=next!=='inicio';
    $('directory').hidden=next!=='buscar';
    document.querySelector('[data-go=admin]').hidden=!manages;
    document.querySelector('[data-go=reservas]').hidden=admin;
    document.querySelector('[data-go=buscar]').hidden=admin;
    $('professional-note').hidden=admin||manages;
    if(next==='buscar') { $('query').value='';renderDirectory(); }
  }
  else if (next === 'reservas') loadBookings();
  else if (next === 'configurar') updateSetup(0);
  else {
    populateSpaces();
    refresh();
  }
}

function updateAuth(create) {
  if (document.getElementById('join').hidden) return;
  createMode = create;
  $('name-label').hidden = !create;
  ui.name.required = create;
  ui.password.autocomplete = create ? 'new-password' : 'current-password';
  $('auth-title').textContent=create?'Crear cuenta':'Iniciar sesión';
  $('auth-intro').textContent=create?'Usa tu nombre y correo. La contraseña debe tener al menos 8 caracteres.':'Accede a tus citas y a tu agenda.';
  ui.name.disabled=!create;
  $('auth-submit').textContent = create ? 'Registrar cuenta' : 'Iniciar sesión';
  $('auth-mode').textContent = create ? 'Ya tengo cuenta' : 'Crear cuenta';
}

function updateSetup(step) {
  setupStep = step;
  for (let index = 0; index < 3; index++) {
    const section = $(`setup-step-${index}`);
    section.hidden = step !== index;
    for (const input of section.querySelectorAll('input')) input.disabled = section.hidden;
    const indicator = document.querySelectorAll('.steps li')[index];
    if (index === step) indicator.setAttribute('aria-current', 'step');
    else indicator.removeAttribute('aria-current');
  }
  $('setup-back').hidden = step === 0;
  $('setup-next').textContent = step === 2 ? 'Publicar agenda' : 'Continuar';
  $(`setup-step-${step}`).querySelector('input')?.focus();
}

$('setup-back').addEventListener('click', () => updateSetup(setupStep - 1));
$('logo').addEventListener('change', async () => {
  preparedLogo = '';
  const preview = $('logo-preview');
  preview.hidden = true;
  const input = $('logo');
  const file = input.files[0];
  input.setCustomValidity('');
  if (!file) return;
  $('setup-next').disabled = true;
  try {
    if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type) || file.size > 15 * 1024 * 1024) {
      throw new Error('Elige un PNG, JPG o WebP de hasta 15 MB.');
    }
    const bitmap = await createImageBitmap(file);
    const scale = Math.min(1, 360 / Math.max(bitmap.width, bitmap.height));
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(bitmap.width * scale));
    canvas.height = Math.max(1, Math.round(bitmap.height * scale));
    canvas.getContext('2d').drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    bitmap.close();
    preparedLogo = canvas.toDataURL('image/webp', 0.82);
    if (preparedLogo.length > 286720) preparedLogo = canvas.toDataURL('image/webp', 0.64);
    if (preparedLogo.length > 286720) throw new Error('Elige una imagen más ligera.');
    const image = logoImage(preparedLogo, 96, 'Vista previa del logo');
    image.className = 'logo-preview';
    preview.replaceChildren(image);
    preview.hidden = false;
    $('logo-status').textContent = 'Logo preparado.';
  } catch (error) {
    preparedLogo = '';
    input.setCustomValidity('No se pudo preparar el logo. Selecciona otra imagen o quita el archivo.');
    $('logo-status').textContent = input.validationMessage;
  } finally {
    $('setup-next').disabled = false;
  }
});

$('setup-form').addEventListener('submit', async event => {
  event.preventDefault();
  if (setupStep < 2) { updateSetup(setupStep + 1); return; }
  $('setup-next').disabled = true;
  try {
    const site = await request('/api/espacios', 'POST', { ruta: $('slug').value.trim(), proposito: $('purpose').value, nombre: $('space-name').value,
      direccion: $('address').value, instrucciones: $('instructions').value, color:$('new-color').value, logo: preparedLogo });
    $('setup-form').reset();syncPalette('new');
    $('slug').oninput();
    preparedLogo = '';
    $('logo-preview').hidden = true;
    $('logo-status').textContent = 'PNG, JPG o WebP. El navegador prepara una versión ligera.';
    await loadSpaces(site.id);
    say(`Agenda creada. ${site.nombre} ya acepta reservas.`, 'success');
    showScreen('admin');
  } catch (error) {
    say(error.message, 'error');
  } finally {
    $('setup-next').disabled = false;
  }
});

for (const section of ['agenda', 'reservas', 'admin', 'configurar']) $(`nav-${section}`).addEventListener('click', () => { say(); showScreen(section==='agenda' && !route ? 'buscar':section); });
ui.lab.addEventListener('change', displayRules);
for (const filter of [ui.lab, ui.day, $('service')]) filter.addEventListener('change', () => changedFilters());
$('auth-mode').addEventListener('click', () => { say(); updateAuth(!createMode); });
ui.auth.addEventListener('submit', async event => {
  event.preventDefault();
  if ($('auth-submit').disabled) return;
  $('auth-submit').disabled = true;
  try {
    const payload = { nombre: ui.name.value, correo: ui.email.value, password: ui.password.value };
    if (createMode) await request('/api/registro', 'POST', payload);
    account = await request('/api/login', 'POST', payload);
    await loadSpaces(pending?.id);
    ui.auth.reset();
    updateAuth(false);
    say(`Sesión iniciada. ${account.nombre}.`, 'success');
    if(pending && account.rol!=='administrador'){
      ui.day.value=pending.day;
      displayMonth=pending.day.slice(0,7);
      $('service').value=pending.service;
      picked=pending.id;
      showScreen('agenda');
    }else {pending=null;showScreen(setupIntent?'configurar':'inicio');setupIntent=false;}
  } catch (error) {
    say(error.message, 'error');
  } finally {
    $('auth-submit').disabled = false;
  }
});
ui.logout.addEventListener('click', async () => {
  try {
    await request('/api/logout', 'POST');
    account = null;
    spaces=[];
    say('Sesión cerrada.');
    showScreen('agenda');
    location.replace(location.pathname);
  } catch (error) { say(error.message, 'error'); }
});

ui.submit.addEventListener('click', async () => {
  if (!activeSlot) return;
  const selected = activeSlot;
  const { minutos, centavos } = selectedService();
  const payload = { ...scheduleFilters(), hora: selected.hora, minutos, centavos };
  $('team').inert = true;
  $('service').disabled = ui.submit.disabled = ui.hours.disabled = ui.lab.disabled = ui.day.disabled = true;
  try {
    if (screen === 'admin') {
      const blocked = selected.estado !== 'bloqueado';
      await request('/api/bloqueos', 'POST', { ...payload, bloqueado: blocked });
      say(blocked ? 'Turno bloqueado.' : 'Turno disponible nuevamente.', 'success');
    } else {
      const saved = await request('/api/reservas', 'POST', payload);
      $('receipt-folio').textContent = `Reserva confirmada · ${saved.folio}`;
      $('receipt-pdf').href = `/api/reservas/${saved.folio}.pdf`;
      if (saved.medico) $('receipt-folio').textContent += ' · '+saved.medico;
      const info = $('mail-info');
      const mail = saved.avisos;
      info.textContent = mail.prueba
        ? 'Vista previa · El envío de correo está desactivado para esta reserva.'
        : 'Confirmación en cola para ' + account.correo + '.';
      const reminder = document.createElement('p');
      reminder.textContent = mail.recordatorio
        ? (mail.prueba ? 'Ejemplo de recordatorio para 24 horas antes.' : 'Recordatorio programado 24 horas antes de la cita.')
        : 'La cita es en 24 horas o menos. Solo se genera la confirmación.';
      info.append(reminder);
      for (const sample of mail.muestras) {
        const panel = document.createElement('details');
        const heading = document.createElement('summary');
        heading.textContent = sample.asunto;
        const body = document.createElement('p');
        body.textContent = sample.texto;
        panel.append(heading, body);
        info.append(panel);
      }
      ui.receipt.hidden = false;
      say(`Reserva confirmada para las ${saved.hora}. Folio ${saved.folio}.`, 'success');
    }
  } catch (error) { say(error.message, 'error'); }
  finally {
    $('team').inert = false;
    $('service').disabled = ui.lab.disabled = ui.day.disabled = false;
    await refresh();
  }
});

const money = cents => (cents/100).toLocaleString('es-MX',{style:'currency',currency:'MXN'}) + ' MXN';
const currentSpace = () => spaces.find(x => x.id === ui.lab.value);
const selectedService = () => currentSpace().servicios[$('service').selectedIndex];
const timeFields = ['inicio','fin','comida','regreso'];
for (const day of ['Lun','Mar','Mié','Jue','Vie','Sáb','Dom']) {
  const label = document.createElement('label');
  const input = document.createElement('input');
  input.type = 'checkbox';
  const span = document.createElement('span');
  span.textContent = day;
  label.append(input,span);
  $('week').append(label);
}
function addRow(group, values) {
  const row = document.createElement('div');
  row.className = 'rule-row';
  const fields = group === 'services'
    ? [['Nombre','text',{maxLength:36}],['Minutos','number',{min:5,max:1439}],['Precio MXN','number',{min:0,max:999999.99,step:0.01}]]
    : [['Desde','date'],['Hasta','date']];
  fields.forEach(([title,type,limits],i)=>{
    const label = document.createElement('label');
    label.textContent = title;
    const input = document.createElement('input');
    Object.assign(input,{type,required:true,value:values[i]},limits);
    label.append(input);
    row.append(label);
  });
  const remove = document.createElement('button');
  Object.assign(remove,{type:'button',className:'outline',textContent:'Quitar'});
  remove.onclick = () => row.remove();
  row.append(remove);
  $(group).append(row);
}
$('add-service').onclick = () => addRow('services',['',30,0]);
$('add-holiday').onclick = () => addRow('holidays',['','']);
let picked = '';
function agendaId() {
  return screen==='agenda' && spaces.some(x=>x.id===picked && x.clinica===ui.lab.value) ? picked : ui.lab.value;
}
function drawTeam(site) {
  const list = spaces.filter(x=>x.clinica && x.clinica===site?.id);
  $('team').hidden = screen!=='agenda' || !list.length;
  $('doctors').replaceChildren();
  if ($('team').hidden) return;
  if (!list.some(x=>x.id===picked) && picked!==site.id) picked=list[0].id;
  for (const doc of [...list,site]) {
    const button=document.createElement('button');
    button.type='button';
    button.setAttribute('aria-pressed',String(doc.id===picked));
    const name=document.createElement('strong');
    name.textContent=doc.medico || 'Sin preferencia';
    const desc=document.createElement('span');
    desc.textContent=doc.especialidad || 'Asignación al azar entre quienes tengan libre el horario elegido.';
    button.append(name,desc);
    if (doc.medico) {
      const score=document.createElement('small');
      score.textContent=doc.votos ? '★ '+doc.promedio.toFixed(1)+' / 5 · '+doc.votos+(doc.votos===1?' opinión':' opiniones') : 'Sin calificaciones';
      button.append(score);
    }
    button.onclick=()=>{
      picked=doc.id;
      for (const child of $('doctors').children) child.setAttribute('aria-pressed',String(button===child));
      changedFilters();
    };
    $('doctors').append(button);
  }
}
$('doctor-form').onsubmit=async event=>{
  event.preventDefault();
  const lab=ui.lab.value;
  event.submitter.disabled=true;
  try {
    const doc=await request('/api/medicos','POST',{laboratorio:lab,nombre:$('doctor-name').value,
      especialidad:$('specialty').value,correo:$('doctor-email').value});
    await loadSpaces(doc.id);
    changedFilters();
    $('preferences').open=true;
    say('Profesional agregado. Personaliza sus horarios y guarda la agenda.','success');
  } catch(error) { $('staff-error').textContent=error.message; }
  finally {event.submitter.disabled=false;}
};
function displayRules() {
  const site = currentSpace();
  if(['admin','agenda'].includes(screen))applyColor(site?.color);
  $('identity').hidden=screen!=='admin'||!site?.gestion||Boolean(site.clinica);
  $('identity').open=false;
  $('edit-color').value=site?.color||'#202126';
  syncPalette('edit');
  drawTeam(site);
  $('staff').hidden=screen!=='admin'||!site?.gestion||Boolean(site.clinica);
  $('staff').open=false;
  $('staff-error').textContent='';
  $('doctor-form').reset();
  $('clinic-services').hidden=Boolean(site?.clinica);
  $('preferences').querySelector('summary').textContent=site?.clinica ? 'Mi horario de atención' :
    site?.equipo ? 'Servicios y horario inicial de nuevos profesionales' : 'Personalizar agenda';
  $('share').hidden = screen !== 'admin' || !site?.ruta;
  if (!$('share').hidden) {
    const link = $('clinic-link');
    link.href = '/' + site.ruta;
    link.textContent = link.href;
    $('local-note').hidden = !['localhost','127.0.0.1','[::1]'].includes(location.hostname);
    $('copy-link').textContent = 'Copiar enlace';
  }
  $('preferences').open = false;
  $('preferences').hidden = screen !== 'admin' || !site?.config;
  $('rules-error').textContent = '';
  const prior = $('service').value;
  $('service').replaceChildren(...(site?.servicios || []).map(x=>new Option(
    x.nombre+' · '+x.minutos+' min · '+money(x.centavos),x.nombre)));
  if (site?.servicios.some(x=>x.nombre===prior)) $('service').value=prior;
  if ($('preferences').hidden) return;
  const cfg = site.config;
  timeFields.forEach(key=>$(key).value=cfg[key]);
  document.querySelectorAll('#week input').forEach((el,i)=>el.checked=cfg.dias.includes(i));
  $('services').replaceChildren();
  $('holidays').replaceChildren();
  cfg.servicios.forEach(x=>addRow('services',[x.nombre,x.minutos,x.centavos/100]));
  cfg.vacaciones.forEach(pair=>addRow('holidays',pair));
}
$('rules').onsubmit = async event => {
  event.preventDefault();
  const site = currentSpace();
  const rows = id=>Array.from($(id).children,row=>Array.from(row.querySelectorAll('input'),el=>el.value));
  const cfg = Object.fromEntries(timeFields.map(k=>[k,$(k).value]));
  cfg.dias = Array.from(document.querySelectorAll('#week input')).flatMap((el,i)=>el.checked?[i]:[]);
  cfg.vacaciones = rows('holidays');
  cfg.servicios = rows('services').map(([nombre,min,price])=>({nombre,minutos:Number(min),centavos:Math.round(price*100)}));
  if (!cfg.servicios.length) { $('rules-error').textContent='Agrega al menos un servicio.'; return; }
  event.submitter.disabled = true;
  try {
    site.config = await request('/api/configuracion','POST',{laboratorio:site.id,...cfg});
    site.servicios = site.config.servicios;
    for (const doc of spaces.filter(x=>x.clinica===site.id)) {
      doc.servicios = site.servicios;
      if(doc.config) doc.config.servicios = site.servicios;
    }
    if (currentSpace() === site) {
      displayRules();
      changedFilters();
      say('Agenda actualizada para '+site.nombre+'.','success');
    }
  } catch(error) { $('rules-error').textContent = error.message; }
  finally { event.submitter.disabled = false; }
};
$('copy-link').onclick = async () => {
  try {
    await navigator.clipboard.writeText($('clinic-link').href);
    $('copy-link').textContent = 'Copiado';
  } catch { window.prompt('Copia este enlace', $('clinic-link').href); }
};
$('slug').oninput = () => {
  $('slug').value = $('slug').value.toLowerCase().replace(/^\/+/, '');
  $('preview-url').textContent = $('slug').value ? location.origin + '/' + $('slug').value : 'Se generará a partir del nombre.';
};
function applyColor(hex='#006b73',el=document.documentElement){
  const rgb=hex.slice(1).match(/../g).map(x=>parseInt(x,16)/255);
  const lum=rgb.reduce((v,c,i)=>v+[.2126,.7152,.0722][i]*(c<=.04045?c/12.92:((c+.055)/1.055)**2.4),0);
  el.style.setProperty('--brand',hex);
  el.style.setProperty('--on',lum>.179?'#000':'#fff');
  el.style.setProperty('--accent',lum>.14?'color-mix(in srgb, var(--brand) 44%, black)':hex);
}
function syncPalette(k){
  const box=$('palette-'+k), color=$(k+'-color').value;
  applyColor(color,box);
  for (const b of box.querySelectorAll('.tones button')) b.setAttribute('aria-pressed',b.dataset.hex===color);
}
for(const k of ['new','edit']){
  const input=$(k+'-color');
  input.oninput=()=>syncPalette(k);
  for(const [name,hex] of Object.entries({Grafito:'#202126',Azul:'#235cd2',Verde:'#007766',Violeta:'#7351bc',Rosa:'#be335c',Naranja:'#ffad56'})){
    const b=document.createElement('button');
    b.type='button';b.dataset.hex=hex;b.style.backgroundColor=hex;b.title=name;b.setAttribute('aria-label',name);
    b.onclick=()=>{input.value=hex;syncPalette(k)};
    $('palette-'+k).querySelector('.tones').append(b);
  }
  syncPalette(k);
}
$('save-color').onclick=async()=>{
  const site=currentSpace();
  try{
    const {color}=await request('/api/color','POST',{laboratorio:site.id,color:$('edit-color').value});
    for(const x of spaces) if(x.id===site.id||x.clinica===site.id)x.color=color;
    if(site===currentSpace())applyColor(color);
    say('Color guardado. Tu enlace ya muestra el cambio.');
  }catch(e){say(e.message,'error')}
};
async function nextVisit(){
  const b=$('next-visit'),user=account;
  b.hidden=true;
  if(user?.rol==='administrador')return;
  try{
    const items=await request('/api/reservas');
    if(user!==account||screen!=='inicio')return;
    const first=items.filter(x=>x.cancelable).sort((a,b)=>(a.fecha+a.hora).localeCompare(b.fecha+b.hora))[0];
    if(!first)return;
    b.textContent='Próxima cita  ·  '+first.laboratorio+'  ·  '+longDate.format(new Date(first.fecha+'T12:00:00'))+' a las '+first.hora+'  →';
    b.onclick=()=>showScreen('reservas');
    b.hidden=false;
  }catch{ /* El historial conserva su propio aviso de error. */ }
}

ui.day.min = localDate();
ui.day.max = localDate(365);
ui.day.value = localDate(1);
displayMonth = ui.day.value.slice(0, 7);
try {
  const [session] = await Promise.all([request('/api/sesion'), loadSpaces()]);
  account = session;
  showScreen('inicio');
} catch (error) { say(error.message, 'error'); }

const googleNote=$('google-note');
function explainGoogle(message){
  googleNote.hidden=false;
  googleNote.textContent=message;
}
const googleError=new URLSearchParams(location.search).get('google');
if(googleError){
  if(!account)openAccess();
  explainGoogle(googleError==='existing'?'Ya registraste este correo. Entra con tu contraseña para proteger tu cuenta.':
    googleError==='config'?'Falta configurar Google en este equipo.':'No se completó el acceso con Google. Vuelve a intentarlo.');
  history.replaceState(null,'',location.pathname);
}
$('google-access').onclick=async()=>{
  try{
    const status=await request('/api/google/status');
    if(status.google) location.assign('/api/google/start'+scopeQuery);
    else explainGoogle('Falta configurar el cliente de Google en este equipo. Puedes entrar con correo y contraseña.');
  }catch(e){explainGoogle(e.message);}
};
