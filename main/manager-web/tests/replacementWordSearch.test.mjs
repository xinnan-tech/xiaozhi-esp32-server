import { parseComponent } from 'vue-template-compiler';
import { expect, it, vi } from 'vitest';
import source from '../src/views/ReplacementWordManagement.vue?raw';
import correctWord from '../src/apis/module/correctWord';
import RequestService from '../src/apis/httpRequest';

vi.mock('../src/apis/api', () => ({ getServiceUrl: () => 'https://example.org' }));
vi.mock('../src/apis/httpRequest', () => ({
  default: { sendRequest: vi.fn(), clearRequestTime: vi.fn() },
}));

it('searches all replacement files, keeps the query on page changes and clears it', () => {
  const requests = [];
  RequestService.sendRequest.mockImplementation(() => ({
    url(url) { this.params = new URL(url).searchParams; return this; },
    method() { return this; },
    success(callback) { this.respond = callback; return this; },
    networkFail() { return this; },
    send() { requests.push(this); },
  }));
  const deps = { Api: { correctWord }, HeaderBar: {}, VersionFooter: {},
    ReplacementWordDialog: {}, CustomButton: {}, CustomTable: {} };
  const script = parseComponent(source).script.content.replace(/^import .*$/gm, '').replace('export default', 'return');
  const component = new Function(...Object.keys(deps), script)(...Object.values(deps));
  const vm = { ...component.data(), ...component.methods, currentPage: 3, searchKeyword: '  A&B_50%  ' };

  vm.handleSearch();
  expect(requests).toHaveLength(1);
  expect(Object.fromEntries(requests[0].params)).toEqual({ page: '1', limit: '10', fileName: 'A&B_50%' });
  vm.goToPage(2);
  expect(requests[1].params.get('fileName')).toBe('A&B_50%');
  requests[1].respond({ data: { code: 0, data: { list: [{ id: 'hit' }], total: 11 } } });
  requests[0].respond({ data: { code: 0, data: { list: [], total: 0 } } });
  expect(vm.paramsList.map(row => row.id)).toEqual(['hit']);
  expect(vm.total).toBe(11);

  vm.searchKeyword = '';
  vm.handleSearch();
  expect(Object.fromEntries(requests[2].params)).toEqual({ page: '1', limit: '10' });
});
