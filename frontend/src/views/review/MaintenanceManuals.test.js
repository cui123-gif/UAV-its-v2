import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h, inject, provide } from 'vue'
import { expect, it, vi } from 'vitest'
import MaintenanceManuals from './MaintenanceManuals.vue'
const { api } = vi.hoisted(() => ({
  api: { candidates: vi.fn(), generate: vi.fn(), get: vi.fn(), save: vi.fn(), submit: vi.fn() },
}))
vi.mock('@/api/business', () => ({ maintenanceApi: api, tasksApi: {list: async()=>[]} }))
vi.mock('vue-router', () => ({useRoute:()=>({query:{detection_id:'100'}}),useRouter:()=>({replace:vi.fn()})}))
const Table = defineComponent({
  props:['data'], setup(props,{slots}) {
    provide('manualRows',()=>props.data)
    return ()=>h('div',slots.default?.())
  },
})
const Column = defineComponent({
  setup(_,{slots}) {const rows=inject('manualRows',()=>[]);return()=>h('div',rows().map(row=>slots.default?.({row})))},
})
const Button = {props:['disabled','loading'],template:'<button :disabled="disabled || loading"><slot/></button>'}
const Dialog = {props:['modelValue'],template:'<div v-if="modelValue"><slot/><footer><slot name="footer"/></footer></div>'}
const Checkbox = {props:['modelValue'],emits:['update:modelValue'],template:'<label><input type="checkbox" :checked="modelValue" @change="$emit(\'update:modelValue\',$event.target.checked)"/><slot/></label>'}
const stubs = {
  'el-table':Table,'el-table-column':Column,'el-button':Button,'el-dialog':Dialog,'el-checkbox':Checkbox,
  'el-select':true,'el-option':true,'el-tag':true,'el-pagination':true,
  ManualDocument:{props:['manual','content'],template:'<div>{{ manual.id }}</div>'},
}
it('generates the confirmed disease manual, requires human acknowledgement and submits the saved revision', async()=>{
  const content={summary:'draft'}
  const draft={id:41,detection_id:100,revision:1,order_id:null,status:'draft',content}
  const ready={...draft,revision:2,order_id:90,status:'pending'}
  api.candidates.mockResolvedValue({items:[{id:100,manual_status:'missing'}],total:1})
  api.generate.mockResolvedValue(draft)
  api.get.mockResolvedValueOnce(draft).mockResolvedValueOnce(ready)
  api.save.mockResolvedValue({...draft,revision:2})
  api.submit.mockResolvedValue(ready)
  const wrapper=mount(MaintenanceManuals,{global:{stubs,directives:{loading:{}}}})
  try {
    await flushPromises()
    expect(api.candidates).toHaveBeenCalledWith(expect.objectContaining({detection_id:100}))
    await wrapper.findAll('button').find(b=>b.text()==='AI 生成手册').trigger('click')
    await flushPromises()
    expect(api.generate).toHaveBeenCalledWith({detection_id:100})
    const button=wrapper.findAll('button').find(b=>b.text()==='保存并递交养护人员')
    expect(button.attributes('disabled')).toBeDefined()
    await wrapper.get('input[type=checkbox]').setValue(true)
    await button.trigger('click')
    await flushPromises()
    expect(api.save).toHaveBeenCalledWith(41,{revision:1,content})
    expect(api.submit).toHaveBeenCalledWith(41,{revision:2,confirmed:true})
  } finally {wrapper.unmount()}
})
