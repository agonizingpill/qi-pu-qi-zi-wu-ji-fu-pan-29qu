        import {request} from '../api.js';
        import {el, display} from '../dom.js';
        import {status, titleBlock} from '../widgets.js';

        const detail = "棋手对签条有异议时，复核员为待查项填入备选值。用签条当时的模型找出能改变分类、改动项最少的组合，并列组合一并保留。";

        function combinations(value) {
          if (!Array.isArray(value) || !value.length) return '—';
          return el('ul', {class:'combos'}, value.map(item =>
            el('li', {}, display(item.changed) + ' → ' + item.label + ' · ' +
              Object.entries(item.values).map(([key, val]) => key + '=' + display(val)).join(' / '))));
        }

        function appealCard(row) {
          return el('article', {class:'record'},
            el('h3', {}, display(row.code) + ' · ' + display(row.status)),
            el('dl', {},
              el('dt', {}, '签条'), el('dd', {}, display(row.flag)),
              el('dt', {}, '结论'), el('dd', {}, display(row.detail)),
              el('dt', {}, '当时模型'), el('dd', {}, display(row.model_version)),
              el('dt', {}, '待查项'), el('dd', {}, display(row.items)),
              el('dt', {}, '备选值'), el('dd', {}, display(row.candidates)),
              el('dt', {}, '已查实'), el('dd', {}, display(row.verified)),
              el('dt', {}, '版本'), el('dd', {}, display(row.revision)),
              el('dt', {}, '运算号'), el('dd', {}, display(row.token)),
              el('dt', {}, '最少改动项'), el('dd', {}, display(row.min_changes)),
              el('dt', {}, '最小组合'), el('dd', {}, combinations(row.combinations))));
        }

        function form(name, label, help, fields, submit) {
          const notice = status('');
          const button = el('button', {type:'submit'}, label);
          const node = el('form', {class:'action', id:name}, el('h3', {}, label), el('p', {}, help),
            el('div', {class:'fields'}, fields.map(field => el('label', {},
              el('span', {}, field.label),
              el('input', {name:field.name, value:field.initial, required:''})))),
            button, notice);
          node.addEventListener('submit', async event => {
            event.preventDefault();
            button.disabled = true;
            notice.className = 'status';
            try {
              const data = Object.fromEntries(new FormData(node).entries());
              const output = await submit(data);
              notice.textContent = '已提交 · ' + display(output.status || output.code);
              notice.classList.add('ok');
              await refresh();
            } catch (error) {
              notice.textContent = error.message;
              notice.classList.add('error');
            } finally { button.disabled = false; }
          });
          return node;
        }

        let panel;
        async function refresh() {
          try {
            const rows = await request('/appeals');
            panel.replaceChildren(el('h2', {}, '异议申诉'),
              rows.length ? el('div', {class:'records stack'}, rows.map(appealCard))
                          : status('暂无申诉记录。'));
          } catch (error) { panel.replaceChildren(status(error.message, 'error')); }
        }

        export const title = '签条异议试算';
        export const key = 'appeals';
        export async function render(root, role) {
          panel = el('section', {class:'ledger'});
          const readJSON = raw => { try { return JSON.parse(raw); } catch { return undefined; } };
          const actions = role === 'reviewer' ? [
            form('open_appeal', '登记异议并试算',
              '只填待查项备选；其余原件项保持原值。',
              [{name:'code', label:'申诉号', initial:'AP-44'},
               {name:'flag', label:'签条号', initial:'FLAG-44'},
               {name:'items', label:'待查项（逗号分隔）', initial:'capture_claim,repeat_move'},
               {name:'candidates', label:'备选值 JSON', initial:'{"capture_claim":[0],"repeat_move":[false]}'}],
              data => request('/appeals/open', {code:data.code, flag:data.flag,
                items:data.items.split(',').map(x => x.trim()).filter(Boolean),
                candidates:readJSON(data.candidates) || {}})),
            form('apply_trial', '采用试算结果',
              '实读值一到，旧版本试算不再采用。',
              [{name:'code', label:'申诉号', initial:'AP-44'},
               {name:'token', label:'运算号', initial:''}],
              data => request('/appeals/apply-trial', data)),
            form('record_reading', '报实读值并重算',
              '已查实的值固定，其余备选继续试算。',
              [{name:'code', label:'申诉号', initial:'AP-44'},
               {name:'values', label:'实读值 JSON', initial:'{"repeat_move":false}'},
               {name:'token', label:'被替运算号（可空）', initial:''}],
              data => request('/appeals/record-reading', {code:data.code,
                values:readJSON(data.values) || {}, token:data.token || null})),
            form('resume', '中断后恢复', '沿用已查实值重新排队。',
              [{name:'code', label:'申诉号', initial:'AP-44'}],
              data => request('/appeals/resume', data)),
          ] : [];
          root.replaceChildren(titleBlock('申诉处理', '签条异议试算', detail),
            el('div', {class:'work ' + (actions.length ? '' : 'stack')}, panel,
              actions.length ? el('section', {class:'actions'}, actions) : null));
          await refresh();
        }
