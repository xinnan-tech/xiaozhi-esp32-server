import { createLocalVue, mount } from '@vue/test-utils';
import ElementUI from 'element-ui';
import { compileToFunctions, parseComponent } from 'vue-template-compiler';
import { describe, expect, it, vi } from 'vitest';
import source from '../src/components/FunctionDialog.vue?raw';
import sharedSource from '../src/components/SharedMcpTools.vue?raw';
import { normalizeSharedTools } from '../src/utils/sharedMcpTools';

const localVue = createLocalVue();
localVue.use(ElementUI);
const { script, template } = parseComponent(source);
const getAgentMcpToolsList = vi.fn();
const waitForInitialization = vi.fn(async () => {});
const getConfig = vi.fn(() => ({ mcpAccessPoint: false }));
const getAgentMcpAccessAddress = vi.fn();
const getSharedMcpCatalog = vi.fn((id, server, ok) => ok({ data: { code: 0, data: server === null ? ['huiyu'] : ['query'] } }));
const api = { agent: { getAgentMcpToolsList, getAgentMcpAccessAddress, getSharedMcpCatalog } };
const body = script => script.content.replace(/^import .*;$/gm, '').replace('export default', 'return');
const shared = parseComponent(sharedSource);
const sharedPanel = { ...new Function('Api', 'normalizeSharedTools', body(shared.script))(api, normalizeSharedTools), ...compileToFunctions(shared.template.content) };
const options = new Function('i18n', 'Api', 'featureManager', 'SharedMcpTools', body(script))({}, api, { waitForInitialization, getConfig }, sharedPanel);

function openDrawer(tools, disabled) {
  return mount({ ...options, ...compileToFunctions(template.content) }, {
    localVue,
    propsData: { agentId: 'test-agent', mcpDisabledTools: disabled },
    data: () => ({ mcpTools: tools, disabledToolsDraft: [...disabled], mcpStatus: 'connected', featureStatus: { mcpAccessPoint: true } }),
    mocks: { $t: key => key },
    stubs: { ElDrawer: { template: '<div><slot/></div>' } },
  });
}

describe('MCP tool selection', () => {
  it('isolates DYCLAW fields, clears cancelled passwords and emits confirmed passwords separately', async () => {
    const drawer = openDrawer([], []);
    const plugin = {
      id: 'SYSTEM_PLUGIN_DYCLAW_KNOWLEDGE', name: 'DYCLAW', params: { url: '' },
      fieldsMeta: [{ key: 'url', label: 'URL', type: 'string' }, { key: 'password', label: '密码', type: 'password' }],
    };
    await drawer.setProps({ allFunctions: [plugin], functions: [{ ...plugin, params: { url: 'https://first.invalid' } }], value: true });
    const password = () => drawer.get('input[type="password"]');
    await vi.waitFor(() => expect(password().element.value).toBe(''));
    await drawer.get('.param-form input[type="text"]').setValue('https://edited.invalid');
    await password().setValue('cancelled-secret');
    drawer.vm.closeDialog();
    expect(drawer.emitted('update-functions')).toBeUndefined();
    expect(drawer.vm.dyclawPasswordDraft).toBe('');
    expect(plugin.params.url).toBe('');
    await drawer.setProps({ value: false });
    await drawer.setProps({ agentId: 'second', functions: [{ ...plugin, params: { url: 'https://second.invalid' } }], value: true });
    await vi.waitFor(() => expect(password().element.value).toBe(''));
    expect(drawer.get('.param-form input[type="text"]').element.value).toBe('https://second.invalid');
    await password().setValue('second-secret');
    drawer.vm.saveSelection();
    expect(drawer.emitted('update-functions')[0][1]).toBe('second-secret');
    expect(drawer.emitted('update-functions')[0][0][0].params).toEqual({ url: 'https://second.invalid' });
    expect(drawer.vm.dyclawPasswordDraft).toBe('');
    drawer.destroy();
  });

  it('keeps discoveries on tab switches but refreshes explicitly and on a new drawer visit', async () => {
    vi.clearAllMocks();
    const drawer = openDrawer([], []);
    const open = async () => {
      getConfig.mockReturnValueOnce({ mcpAccessPoint: true });
      await drawer.setProps({ value: true, sharedDisabledTools: normalizeSharedTools({}) });
      await vi.waitFor(() => expect(drawer.find('.shared-tools .tool-grid input').exists()).toBe(true));
    };
    const tab = name => drawer.get(`#tab-${name}`).trigger('click');
    await open();
    expect(getAgentMcpToolsList).not.toHaveBeenCalled();
    await drawer.get('.shared-tools .tool-grid input').setChecked(false);
    await tab('endpoint');
    getAgentMcpToolsList.mock.calls[0][1]({ data: { code: 0, data: [] } }); // an empty result is still a result
    await tab('shared');
    expect(getSharedMcpCatalog).toHaveBeenCalledTimes(2); // directory + selected service
    expect(drawer.get('.shared-tools .tool-grid input').element.checked).toBe(false);
    await drawer.get('.shared-refresh').trigger('click');
    await vi.waitFor(() => expect(getSharedMcpCatalog).toHaveBeenCalledTimes(4));
    await tab('endpoint');
    expect(getAgentMcpAccessAddress).toHaveBeenCalledTimes(1);
    expect(getAgentMcpToolsList).toHaveBeenCalledTimes(1);
    await drawer.get('.refresh-btn').trigger('click');
    expect(getAgentMcpToolsList).toHaveBeenCalledTimes(2);
    const oldReply = getAgentMcpToolsList.mock.calls[1][1];
    await drawer.setProps({ value: false });
    await open();
    await tab('endpoint');
    expect(getSharedMcpCatalog).toHaveBeenCalledTimes(6);
    expect(getAgentMcpToolsList).toHaveBeenCalledTimes(3);
    oldReply({ data: { code: 0, data: ['stale'] } });
    expect(drawer.vm.mcpStatus).toBe('loading');
    expect(drawer.vm.mcpTools).not.toContain('stale');
    await drawer.vm.$nextTick();
    drawer.destroy();
  });

  it('does not confirm empty drafts while feature metadata is still loading', async () => {
    let finish;
    waitForInitialization.mockReturnValueOnce(new Promise(resolve => { finish = resolve; }));
    const drawer = openDrawer([], ['offline']);
    await drawer.setProps({ value: true, sharedDisabledTools: {} });
    expect(drawer.get('.drawer-footer .el-button--primary').element.disabled).toBe(true);
    drawer.vm.saveSelection();
    expect(drawer.emitted('update-mcp-disabled-tools')).toBeUndefined();
    finish();
    await new Promise(resolve => setTimeout(resolve, 0));
    drawer.vm.saveSelection();
    expect(drawer.emitted('update-mcp-disabled-tools')).toEqual([[['offline']]]);
    drawer.destroy();
  });

  it('edits shared tools without a dedicated endpoint and only returns the draft on confirmation', async () => {
    const drawer = openDrawer([], []);
    const saved = Object.freeze({ huiyu: ['offline'] });
    await drawer.setProps({ sharedDisabledTools: saved, value: true });
    const panel = drawer.getComponent(sharedPanel);
    expect(panel.props('value')).toEqual(saved);
    panel.vm.$emit('input', { huiyu: ['offline', 'call'] });
    drawer.vm.closeDialog();
    expect(drawer.emitted('update-shared-tools')).toBeUndefined();
    await drawer.setProps({ value: false });
    await drawer.setProps({ value: true });
    expect(drawer.getComponent(sharedPanel).props('value')).toEqual(saved);
    drawer.getComponent(sharedPanel).vm.$emit('input', { huiyu: ['offline', 'call'] });
    const confirm = drawer.get('.drawer-footer .el-button--primary');
    await vi.waitFor(() => expect(confirm.element.disabled).toBe(false));
    await confirm.trigger('click');
    expect(drawer.emitted('update-shared-tools')).toEqual([[{ huiyu: ['offline', 'call'] }]]);
    drawer.destroy();
  });

  it('toggles only discovered tools, tracks individual changes and keeps edits in the drawer', async () => {
    const drawer = openDrawer(['query-order', 'cancel-order'], ['offline-tool', 'cancel-order']);
    const header = drawer.get('.mcp-right .mcp-header');
    const all = header.get('input[type="checkbox"]');
    expect(header.getComponent(ElementUI.Checkbox).props('indeterminate')).toBe(true);
    await all.setChecked(true);
    expect(drawer.vm.disabledToolsDraft).toEqual(['offline-tool']);
    expect(drawer.vm.enabledCount).toBe(2);
    expect(all.element.checked).toBe(true);
    await all.setChecked(false);
    expect(drawer.vm.disabledToolsDraft).toEqual(['offline-tool', 'query-order', 'cancel-order']);
    expect(drawer.vm.enabledCount).toBe(0);
    await drawer.get('.tool-check-item input').setChecked(true);
    expect(header.getComponent(ElementUI.Checkbox).props('indeterminate')).toBe(true);
    expect(drawer.emitted('update-mcp-disabled-tools')).toBeUndefined();
    expect(drawer.props('mcpDisabledTools')).toEqual(['offline-tool', 'cancel-order']);
    drawer.destroy();
  });

  it('blocks repeated refreshes during discovery and allows retry after success or failure', async () => {
    getAgentMcpToolsList.mockClear();
    const drawer = openDrawer(['query-order'], []);
    const button = drawer.get('.refresh-btn').element;
    drawer.vm.loadMcpTools(); // automatic discovery when the drawer opens
    await drawer.vm.$nextTick();
    expect(button.disabled).toBe(true);
    button.click();
    expect(getAgentMcpToolsList).toHaveBeenCalledTimes(1);

    getAgentMcpToolsList.mock.calls[0][1]({ data: { code: 0, data: [] } });
    await drawer.vm.$nextTick();
    expect(button.disabled).toBe(false);
    button.click();
    button.click(); // before Vue updates the native disabled attribute
    expect(getAgentMcpToolsList).toHaveBeenCalledTimes(2);
    await drawer.vm.$nextTick();
    expect(button.disabled).toBe(true);

    getAgentMcpToolsList.mock.calls[1][2](new Error('connection lost'));
    await drawer.vm.$nextTick();
    expect(button.disabled).toBe(false);
    expect(drawer.vm.mcpStatus).toBe('failed');
    button.click();
    expect(getAgentMcpToolsList).toHaveBeenCalledTimes(3);
    drawer.destroy();
  });

  it('disables select-all when no tools are discovered', () => {
    const drawer = openDrawer([], ['offline-tool']);
    const all = drawer.find('.mcp-right .mcp-header input[type="checkbox"]');
    expect(all.exists()).toBe(true);
    expect(all.element.disabled).toBe(true);
    expect(all.element.checked).toBe(false);
    drawer.destroy();
  });
});
