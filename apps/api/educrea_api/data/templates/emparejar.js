// Plantilla «Emparejar»: cada elemento de la izquierda se relaciona con uno de la derecha mediante un desplegable
// (accesible con teclado y lector de pantalla; sin arrastrar). Varias parejas pueden compartir la misma respuesta
// (por ejemplo, instrumentos de la misma familia): las opciones no se repiten y se corrige por el texto elegido.
(function () {
  'use strict'
  var E = window.EDU, h = E.h, pairs = E.D.pairs || []
  var options = E.shuffle(pairs.map(function (p) { return p.right }).filter(function (text, i, all) { return all.indexOf(text) === i }))
  var rows = []
  var list = h('ol', { class: 'lista' })
  pairs.forEach(function (pair, index) {
    var id = 'e' + index
    var select = h('select', { id: id }, h('option', { value: '', text: E.label('choose', 'Elige…') }))
    options.forEach(function (text) { select.append(h('option', { value: text, text: text })) })
    var mark = h('span', { id: id + '-resultado', 'aria-live': 'polite' })
    select.setAttribute('aria-describedby', mark.id)
    rows.push({ select: select, mark: mark, answer: pair.right, why: pair.feedback })
    list.append(h('li', { class: 'bloque' }, h('div', { class: 'fila' },
      h('label', { for: id }, E.image(pair), h('strong', { text: pair.left })), E.choices(select, pair.left)), mark))
  })
  var result = h('p', { class: 'resultado' })
  function check() {
    var right = 0
    rows.forEach(function (row) {
      var ok = row.select.value !== '' && row.select.value === row.answer
      if (ok) right++
      row.mark.className = ok ? 'bien' : 'mal'
      row.mark.textContent = ok ? E.label('correct', '¡Correcto!') : row.select.value !== '' ? E.label('incorrect', 'No es correcto.') : E.label('unanswered', 'Sin responder.')
      if (row.why && row.select.value !== '') row.mark.textContent += ' ' + row.why
    })
    result.textContent = E.score(right, rows.length)
    E.say(result.textContent)
    E.report(right, rows.length)
  }
  function retry() { rows.forEach(function (row) { row.select.value = ''; if (row.select.repaint) row.select.repaint(); row.mark.textContent = '' }); result.textContent = ''
    var first = E.app.querySelector('.ficha-grande') || (rows[0] && rows[0].select); if (first) first.focus() }
  // A drop-down is closed on paper: the answers to choose from are listed there.
  if (!(E.D.accessibility || {}).early) E.app.append(h('p', { class: 'solo-papel', text: options.join(' · ') }))
  E.app.append(list, h('div', { class: 'acciones' }, E.button(E.label('check', 'Comprobar'), check, true), E.button(E.label('retry', 'Volver a empezar'), retry)), result)
})()
