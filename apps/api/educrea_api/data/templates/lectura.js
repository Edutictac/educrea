// Plantilla «Lectura por partes»: el texto se descubre sección a sección; cada parte puede tener «Saber más»
// (<details>) y una pregunta de comprensión con respuesta inmediata.
(function () {
  'use strict'
  var E = window.EDU, h = E.h, sections = E.D.sections || []
  var shown = 0
  var container = h('div', {})
  var next = E.button(E.label('next', 'Continuar'), reveal, true)
  var progress = h('p', { class: 'pista', 'aria-live': 'polite' })
  function question(q, index) {
    var set = h('fieldset', { class: 'bloque' }, h('legend', { text: q.text }))
    var mark = h('p', { 'aria-live': 'polite' })
    ;(q.options || []).forEach(function (option, value) {
      var input = h('input', { type: 'radio', name: 'l' + index, value: value })
      input.addEventListener('change', function () {
        var ok = value === q.answer
        mark.className = ok ? 'bien' : 'mal'
        mark.textContent = (ok ? E.label('correct', '¡Correcto!') : E.label('incorrect', 'No es correcto.')) + (q.feedback ? ' ' + q.feedback : '')
      })
      set.append(h('label', { class: 'opcion' }, input, h('span', { text: option })))
    })
    set.append(mark)
    return set
  }
  function build(index) {
    var s = sections[index]
    var part = h('section', { class: 'bloque aparece' }, h('h2', { text: s.heading, tabindex: '-1' }), E.image(s), h('p', { text: s.text }))
    if (s.more) part.append(h('details', {}, h('summary', { text: E.label('more', 'Saber más') }), h('p', { text: s.more })))
    if (s.question) part.append(question(s.question, index))
    return part
  }
  function reveal() {
    if (shown >= sections.length) return
    var part = build(shown), heading = part.querySelector('h2')
    container.append(part)
    shown++
    progress.textContent = shown + ' / ' + sections.length
    if (shown >= sections.length) { next.disabled = true; next.textContent = E.label('done', '¡Has terminado!'); E.complete() }
    if (shown > 1) { heading.focus(); heading.scrollIntoView({ block: 'start' }) }
  }
  // On paper there is no «Continue»: print the whole text, with «Learn more» open, and restore the screen afterwards.
  window.addEventListener('beforeprint', function () {
    for (var i = shown; i < sections.length; i++) { var part = build(i); part.className = 'bloque solo-papel'; container.append(part) }
    container.querySelectorAll('details:not([open])').forEach(function (more) { more.open = true; more.setAttribute('data-papel', '') })
  })
  window.addEventListener('afterprint', function () {
    container.querySelectorAll('.solo-papel').forEach(function (part) { part.remove() })
    container.querySelectorAll('details[data-papel]').forEach(function (more) { more.open = false; more.removeAttribute('data-papel') })
  })
  E.app.append(container, h('div', { class: 'acciones' }, next), progress)
  reveal()
})()
