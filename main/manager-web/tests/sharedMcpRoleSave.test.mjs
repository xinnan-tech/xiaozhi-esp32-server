import { parseComponent } from 'vue-template-compiler';
import { expect, it, vi } from 'vitest';
import source from '../src/views/roleConfig.vue?raw';
import { normalizeSharedTools } from '../src/utils/sharedMcpTools';

it('submits the confirmed shared draft only when changed; success acknowledges the sent value, not newer edits', async () => {
  const put = vi.fn();
  const deps = { Api: { agent: { updateAgentConfig: put } }, i18n: { t: k => k }, normalizeSharedTools,
    HeaderBar: {}, FunctionDialog: {}, ContextProviderDialog: {}, TtsAdvancedSettings: {}, AgentSnapshotDialog: {}, VersionFooter: {} };
  const script = parseComponent(source).script.content.replace(/^import .*$/gm, '').replace('export default', 'return');
  const component = new Function(...Object.keys(deps), script)(...Object.values(deps));
  const { methods } = component;
  const saved = normalizeSharedTools({ huiyu: ['old'] });
  const vm = { ...methods, loadedAgentId: 'a', form: { model: {} }, $route: { query: { agentId: 'a' } }, originalTagNames: [], dynamicTags: [],
    originalFunctions: [], currentFunctions: [], mcpEndpointDisabledTools: [], originalMcpEndpointDisabledTools: [],
    originalMcpServerDisabledTools: saved, mcpServerDisabledTools: saved, $message: { success() {} },
    fetchCurrentVersion() {}, captureTtsDraft() {} };
  await vm.saveConfig();
  expect(put.mock.calls[0][1]).not.toHaveProperty('mcpServerDisabledTools');
  put.mock.calls[0][2]({ data: { code: 0 } });
  vm.mcpServerDisabledTools = normalizeSharedTools({});
  vm.handleDialogClosed(true);
  vm.handleDialogClosed(false); // cancelling a later drawer does not discard the confirmed page draft
  await vm.saveConfig();
  const [, body, complete] = put.mock.calls[1];
  expect(body.mcpServerDisabledTools).toEqual({});
  vm.mcpServerDisabledTools = normalizeSharedTools({ Other: ['X'] });
  await vm.saveConfig(); // still waiting for the previous PUT
  expect(put).toHaveBeenCalledTimes(2);
  complete({ data: { code: 0 } });
  expect(vm.originalMcpServerDisabledTools).toEqual({});
  expect(vm.mcpServerDisabledTools).toEqual({ Other: ['X'] });
  await vm.saveConfig();
  expect(put.mock.calls[2][1].mcpServerDisabledTools).toEqual({ Other: ['X'] });
  put.mock.calls[2][2]({ data: { code: 0 } });
  vm.$route.query.agentId = 'b';
  await vm.saveConfig(); // navigation changed, but B's role has not arrived yet
  expect(put).toHaveBeenCalledTimes(3);
  vm.reloadAgentPage = vi.fn();
  component.watch['$route.query.agentId'].call(vm, 'b');
  expect(vm.reloadAgentPage).toHaveBeenCalledWith('b', { closeEditors: true });
});

it('keeps a confirmed DYCLAW password when later drawer edits are cancelled or change only the session', () => {
  const put = vi.fn();
  const deps = { Api: { agent: { updateAgentConfig: put } }, HeaderBar: {}, FunctionDialog: {},
    ContextProviderDialog: {}, TtsAdvancedSettings: {}, AgentSnapshotDialog: {}, VersionFooter: {} };
  const script = parseComponent(source).script.content.replace(/^import .*$/gm, '').replace('export default', 'return');
  const { methods } = new Function(...Object.keys(deps), script)(...Object.values(deps));
  const plugin = { id: 'SYSTEM_PLUGIN_DYCLAW_KNOWLEDGE', params: { url: 'https://example.invalid', username: 'test-user', knowledge_session_id: 'original-session' } };
  const vm = { ...methods, loadedAgentId: 'a', form: { model: {} }, $route: { query: { agentId: 'a' } },
    originalTagNames: [], dynamicTags: [], currentFunctions: [plugin], originalFunctions: [plugin],
    mcpEndpointDisabledTools: [], originalMcpEndpointDisabledTools: [], mcpServerDisabledTools: null, dyclawPasswordDraft: 'pending-password' };

  vm.handleDialogClosed(false);
  expect(vm.dyclawPasswordDraft).toBe('pending-password');
  const updatedParams = { ...plugin.params, knowledge_session_id: 'new-session' };
  vm.handleUpdateFunctions([{ ...plugin, params: updatedParams }]);
  vm.handleDialogClosed(true);
  vm.saveConfig();
  expect(put.mock.calls[0][1].functions).toEqual([{ pluginId: plugin.id, paramInfo: updatedParams, dyclawPassword: 'pending-password' }]);

  vm.handleUpdateFunctions([{ ...plugin, params: { ...updatedParams, username: 'other-user' } }]);
  expect(vm.dyclawPasswordDraft).toBe('');
  vm.dyclawPasswordDraft = 'replacement-password';
  vm.handleUpdateFunctions([]);
  expect(vm.dyclawPasswordDraft).toBe('');
});
