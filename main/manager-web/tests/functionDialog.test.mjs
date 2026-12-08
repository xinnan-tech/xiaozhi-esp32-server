import Vue from 'vue';
import InputNumberModule from 'element-ui/lib/input-number';
import { parseComponent } from 'vue-template-compiler';
import { expect, it } from 'vitest';
import source from '../src/components/FunctionDialog.vue?raw';

const script = parseComponent(source).script.content
  .replace(/^import .*;$/gm, '')
  .replace('export default', 'return');
const component = new Function('i18n', script)(undefined);
const InputNumber = InputNumberModule.default ?? InputNumberModule;

it('edits and saves a numeric plugin parameter from a legacy string value', async () => {
  const field = { key: 'llm_probability', type: 'number', min: 0, max: 100, default: 20 };
  const func = { id: 'joke', name: '随机笑话', params: { llm_probability: '20' }, fieldsMeta: [field] };
  const dialog = new Vue({ ...component, propsData: { agentId: 'agent', allFunctions: [func] } });
  dialog.selectedNames = [func.name];
  dialog.handleFunctionClick(func);
  const numberInput = new Vue({
    render: h => h(InputNumber, {
      props: { value: dialog.numberParamValue(field), min: field.min, max: field.max },
      on: { change: value => dialog.handleParamChange(dialog.currentFunction, field.key, value) },
    }),
  }).$mount();
  const input = numberInput.$children[0];
  try {
    expect(input.displayValue).toBe(20);
    input.increase();
    await Vue.nextTick();
    input.increase();
    await Vue.nextTick();
    expect(input.displayValue).toBe(22);
    input.handleInputChange('0');
    await Vue.nextTick();

    let functions;
    dialog.$on('update-functions', value => { functions = value; });
    dialog.saveSelection();
    expect(functions).toEqual([{ id: 'joke', name: '随机笑话', params: { llm_probability: 0 } }]);
  } finally {
    numberInput.$destroy();
    dialog.$destroy();
  }
});
