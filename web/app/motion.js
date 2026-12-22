export function enable() {
  for (const card of document.querySelectorAll('.gallery article')) {
    card.animate([{ opacity: 0.7, transform: 'translateY(8px)' }, { opacity: 1, transform: 'none' }],
      { duration: 230, easing: 'ease-out' })
  }
}
