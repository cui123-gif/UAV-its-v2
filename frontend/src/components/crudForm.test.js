import { describe, expect, it } from 'vitest'
import { prepareCrudPayload } from './crudForm'

describe('prepareCrudPayload', () => {
  it('rejects missing required fields', () => {
    expect(prepareCrudPayload({ code: ' ', name: '航线' }, [{ prop: 'code', label: '航线编号', required: true }])).toEqual({ error: '请填写航线编号' })
  })

  it('converts numeric input and removes table-only fields', () => {
    expect(prepareCrudPayload({ id: 3, code: 'R1', altitude_m: '120', road_id: '' }, [
      { prop: 'code', label: '编号', required: true },
      { prop: 'altitude_m', label: '高度', type: 'number' },
      { prop: 'road_id', label: '路段', type: 'number' },
    ])).toEqual({ data: { code: 'R1', altitude_m: 120, road_id: null } })
  })
})
