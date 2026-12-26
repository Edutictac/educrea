// Plantilla «Ordenar»: los pasos aparecen desordenados y se mueven con los botones Subir y Bajar.
(function () {
  'use strict'
  var E = window.EDU, h = E.h, items = E.D.items || []
  var order = E.shuffle(items.map(function (_, i) { return i }))
  var list = h('ol', { class: 'lista' })
  var result = h('p', { class: 'resultado' })
  function text(i) { return typeof items[i] === 'string' ? items[i] : items[i].text }
  // Two steps with the same text and picture cannot be told apart, so either of them is right.
  function same(a, b) { return a === b || (text(a) === text(b) && (items[a].image || '') === (items[b].image || '')) }
  // Never start already solved, also when repeated steps make another order look right.
  function solved() { return order.every(function (item, position) { return same(item, position) }) }
  if (solved()) order.reverse()
  if (solved()) {
    var swap = order.findIndex(function (_, i) { return i + 1 < order.length && !same(i, i + 1) })
    if (swap >= 0) { var moved = order[swap]; order[swap] = order[swap + 1]; order[swap + 1] = moved }
  }
  function render(focus, solved) {
    list.textContent = ''
    order.forEach(function (item, position) {
      var up = h('button', { type: 'button', text: '↑ ' + E.label('up', 'Subir'), 'aria-label': E.label('up', 'Subir') + ': ' + text(item), disabled: position === 0,
        onclick: function () { move(position, -1) } })
      var down = h('button', { type: 'button', text: '↓ ' + E.label('down', 'Bajar'), 'aria-label': E.label('down', 'Bajar') + ': ' + text(item), disabled: position === order.length - 1,
        onclick: function () { move(position, 1) } })
      list.append(h('li', { class: 'bloque' }, h('div', { class: 'fila' }, h('span', {}, E.image(items[item]), h('strong', { text: (position + 1) + '. ' + text(item) })),
        h('span', { class: 'acciones' }, up, down)),
        solved && items[item].feedback ? h('p', { class: 'bien', text: items[item].feedback }) : null))
      if (focus && focus.item === item) setTimeout(function () { (focus.up && !up.disabled ? up : down.disabled ? up : down).focus() })
    })
  }
  function move(position, delta) {
    var target = position + delta
    var item = order[position]
    order[position] = order[target]; order[target] = item
    result.textContent = ''
    render({ item: item, up: delta < 0 })
    E.say(text(item) + ': ' + E.label('position', 'posición') + ' ' + (target + 1))
  }
  function check() {
    var right = order.filter(function (item, position) { return same(item, position) }).length
    result.className = 'resultado ' + (right === order.length ? 'bien' : 'mal')
    result.textContent = right === order.length ? E.label('allRight', '¡Todo en orden!') : E.score(right, order.length) + ' ' + E.label('inPlace', 'en su sitio.')
    render(null, right === order.length) // the reasons, only when they no longer give the order away
    E.say(result.textContent)
    E.report(right, order.length)
  }
  render()
  E.app.append(list, h('div', { class: 'acciones' }, E.button(E.label('check', 'Comprobar'), check, true)), result)
})()
