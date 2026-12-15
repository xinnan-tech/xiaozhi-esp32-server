import { createLocalVue, mount } from '@vue/test-utils';
import ElementUI from 'element-ui';
import { compileToFunctions, parseComponent } from 'vue-template-compiler';
import { describe, expect, it } from 'vitest';
import source from '../src/components/SharedMcpTools.vue?raw';
import { normalizeSharedTools } from '../src/utils/sharedMcpTools';

const localVue = createLocalVue();
localVue.use(ElementUI);
const { template, script } = parseComponent(source);
const tick = () => new Promise(resolve => setTimeout(resolve, 0));
function open(initial = {}) {
  const requests = [];
  const api = { agent: { getSharedMcpCatalog: (id, key, ok, fail) => requests.push({ key, done: data => ok({ data: { code: 0, data } }), fail }) } };
  const options = new Function('Api', 'normalizeSharedTools', script.content.replace(/^import .*;$/gm, '').replace('export default', 'return'))(api, normalizeSharedTools);
  const drawer = mount({ ...options, ...compileToFunctions(template.content) }, { localVue, propsData: { agentId: 'a', value: normalizeSharedTools(initial) }, mocks: { $t: key => key } });
  drawer.vm.$on('input', value => drawer.setProps({ value }));
  return { drawer, requests };
}

describe('shared MCP catalog', () => {
  it('labels discovered tools consistently and shows the selected service name only in the service list', async () => {
    const { drawer, requests } = open();
    requests[0].done(['huiyu']); await tick();
    requests[1].done(['get_health_data']); await tick();
    expect(drawer.get('.servers [aria-pressed="true"]').text()).toBe('huiyu');
    const right = drawer.get('.shared-tools');
    expect(right.findAll('h3').wrappers.map(title => title.text())).toEqual(['functionDialog.discoveredTools']);
    expect(right.text()).not.toContain('huiyu');
    drawer.destroy();
  });

  it('discovers only the selected JSON key, ignores stale replies, and preserves offline and other-service choices', async () => {
    const { drawer, requests } = open({ huiyu: ['offline'], Calendar: ['Shared'] });
    expect(requests.map(r => r.key)).toEqual([null]);
    requests[0].done(['huiyu', 'Calendar']); await tick();
    expect(requests.map(r => r.key)).toEqual([null, 'huiyu']);
    await drawer.get('[title="Calendar"]').trigger('click');
    requests[2].done(['Shared']); await tick();
    requests[1].done(['Old']); await tick();
    expect(drawer.text()).not.toContain('Old');
    await drawer.get('.shared-tools .mcp-header input[type="checkbox"]').setChecked(true);
    expect(drawer.props('value')).toEqual({ huiyu: ['offline'] });
    await drawer.get('[title="huiyu"]').trigger('click');
    requests[3].done(['Shared', 'query.health']); await tick();
    await drawer.get('.shared-tools .mcp-header input[type="checkbox"]').setChecked(false);
    expect(drawer.props('value')).toEqual({ huiyu: ['Shared', 'offline', 'query.health'] });
    drawer.destroy();
  });

  it('does not turn a failure into an empty directory or clear saved choices', async () => {
    const { drawer, requests } = open({ huiyu: ['emergency_call'] });
    expect(drawer.get('.shared-refresh').element.disabled).toBe(true);
    requests[0].fail(); await tick();
    expect(drawer.text()).toContain('functionDialog.noToolsOrUnknown');
    expect(drawer.text()).not.toContain('functionDialog.loadFailed');
    expect(drawer.emitted('input')).toBeUndefined();
    await drawer.get('.shared-refresh').trigger('click');
    requests[1].done([]); await tick();
    expect(drawer.text()).toContain('functionDialog.noSharedServices');
    drawer.destroy();
  });

  it('keeps literal keys, including object methods, and rejects a malformed policy', () => {
    const policy = normalizeSharedTools(JSON.parse('{"__proto__":["X","x","X"],"toString":["tool"]}'));
    expect(policy.__proto__).toEqual(['X', 'x']);
    expect(policy.toString).toEqual(['tool']);
    expect(() => normalizeSharedTools({ huiyu: [1] })).toThrow();
  });
});
