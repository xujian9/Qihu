export function characterErrorRate(expected: string, recognized: string) {
  const normalize = (value: string) => Array.from(value.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]/gu, ''))
  const reference = normalize(expected)
  if (!reference.length) return undefined
  let row = Array.from({ length: reference.length + 1 }, (_, index) => index)
  normalize(recognized).forEach((character, position) => {
    const next = [position + 1]
    reference.forEach((target, index) => {
      next.push(Math.min(row[index + 1] + 1, next[index] + 1, row[index] + Number(character !== target)))
    })
    row = next
  })
  return { errors: row[reference.length], referenceLength: reference.length, rate: row[reference.length] / reference.length }
}
