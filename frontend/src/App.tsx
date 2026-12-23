
import { useEffect, useMemo, useState } from 'react';
import {
  Activity, Package, MessageSquare, RefreshCw, Search,
  ShieldCheck, Send, UserRound, ArrowUpRight, CheckCircle2,
  Clock3, AlertTriangle, LayoutDashboard
} from 'lucide-react';
import { api } from './api';

type Shipment = {
  awb: string;
  customer: string;
  city: string;
  reason: string;
  language: string;
  status: string;
  outcome: string;
  contacted: boolean;
  rescued: boolean;
  human_takeover: boolean;
};

type Msg = {
  sender: string;
  text: string;
  at?: string;
};

export default function App() {
  const [tab, setTab] = useState('Overview');
  const [stats, setStats] = useState<any>({});
  const [rows, setRows] = useState<Shipment[]>([]);
  const [query, setQuery] = useState('');
  const [selected, setSelected] = useState<Shipment | null>(null);
  const [convId, setConvId] = useState<number | null>(null);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [draft, setDraft] = useState('');
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');

  async function refresh() {
    try {
      const [dashboard, shipments] = await Promise.all([
        api.dashboard(),
        api.shipments(query)
      ]);

      setStats(dashboard);
      setRows(shipments);
    } catch (e: any) {
      setNotice(e.message + ' — check FastAPI.');
    }
  }

  useEffect(() => {
    refresh();

    const timer = setInterval(() => {
      refresh();
    }, 12000);

    return () => clearInterval(timer);
  }, [query]);

  const filtered = useMemo(() => rows, [rows]);

  async function sync() {
    setBusy(true);
    setNotice('');

    try {
      const result = await api.sync();
      setNotice(`Synced ${result.synced} NDR events`);
      await refresh();
    } catch (e: any) {
      setNotice(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function loadDemo() {
    setBusy(true);
    setNotice('');

    try {
      const result = await api.seedDemo();

      setNotice(
        result.message || `${result.created} demo shipments created`
      );

      await refresh();
    } catch (e: any) {
      setNotice('Demo data error: ' + e.message);
    } finally {
      setBusy(false);
    }
  }

  async function openChat(shipment: Shipment) {
    setSelected(shipment);
    setTab('Conversations');
    setConvId(null);
    setMsgs([]);
    setDraft('');
    setBusy(true);
    setNotice('');

    try {
      const result = await api.start(shipment.awb);

      setConvId(result.conversation_id);

      setMsgs(
        result.messages.map((message: any) => ({
          sender: 'agent',
          text: message.text
        }))
      );

      await refresh();
    } catch (e: any) {
      setNotice('Unable to open conversation: ' + e.message);
    } finally {
      setBusy(false);
    }
  }

  async function send() {
    const text = draft.trim();

    if (!text) {
      setNotice('Please enter a message.');
      return;
    }

    if (!convId) {
      setNotice('Please open a shipment conversation first.');
      return;
    }

    if (busy) return;

    setBusy(true);
    setNotice('');

    try {
      const result = await api.send(convId, text);

      setMsgs(current => [
        ...current,
        { sender: 'customer', text },
        ...result.messages.map((message: any) => ({
          sender: 'agent',
          text: message.text
        }))
      ]);

      setDraft('');
      await refresh();
    } catch (e: any) {
      setNotice('Message failed: ' + e.message);
    } finally {
      setBusy(false);
    }
  }

  async function takeover() {
    if (!selected) return;

    setBusy(true);

    try {
      await api.takeover(selected.awb);
      setNotice('Human takeover enabled');
      await refresh();
    } catch (e: any) {
      setNotice('Takeover failed: ' + e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="logo">D</div>
          <div>
            <b>Dellivery</b>
            <small>NDR RESCUE</small>
          </div>
        </div>

        <div className="navlabel">WORKSPACE</div>

        {[
          ['Overview', LayoutDashboard],
          ['Shipments', Package],
          ['Conversations', MessageSquare],
          ['Activity', Activity],
          ['Safety', ShieldCheck]
        ].map(([name, Icon]: any) => (
          <button
            className={'nav ' + (tab === name ? 'active' : '')}
            onClick={() => setTab(name)}
            key={name}
          >
            <Icon size={18} />
            {name}
          </button>
        ))}

        <div className="sidefoot">
          <span className="live"></span>
          TMS connection ready
          <br />
          <small>Polling / API integration</small>
        </div>
      </aside>

      <main className="main">
        <header>
          <div>
            <div className="eyebrow">
              OPERATIONS / {tab.toUpperCase()}
            </div>

            <h1>
              {tab === 'Overview'
                ? 'NDR Recovery Overview'
                : tab}
            </h1>
          </div>

          <div className="headeractions">
            <span className="status">
              <i /> Pilot environment
            </span>

            <button
              className="secondary"
              onClick={sync}
              disabled={busy}
            >
              <RefreshCw size={16} />
              {busy ? 'Please wait' : 'Sync TMS'}
            </button>
          </div>
        </header>

        {notice && (
          <div
            className="notice"
            onClick={() => setNotice('')}
          >
            {notice} <b>×</b>
          </div>
        )}

        {/* OVERVIEW */}

        {tab === 'Overview' && (
          <>
            <div className="welcome">
              <div>
                <h2>
                  Recover more deliveries.
                  <br />
                  <em>Reduce avoidable RTO.</em>
                </h2>

                <p>
                  Track NDR outreach, confirmed actions and
                  delivery recovery in one place.
                </p>
              </div>

              <div className="welcomeicon">
                <Package size={54} />
              </div>
            </div>

            <div className="metrics">
              {[
                ['Total NDRs', stats.total_shipments || 0, Package],
                ['Customers contacted', stats.contacted || 0, MessageSquare],
                ['Shipments rescued', stats.rescued || 0, CheckCircle2],
                ['Rescue rate', (stats.rescue_rate || 0) + '%', Activity]
              ].map(([label, value, Icon]: any) => (
                <div className="metric" key={label}>
                  <div className="metrichead">
                    <span>{label}</span>
                    <Icon size={18} />
                  </div>

                  <strong>{value}</strong>
                  <small>Current pilot data</small>
                </div>
              ))}
            </div>

            <section className="panel">
              <div className="panelhead">
                <div>
                  <h3>Recent NDR shipments</h3>
                  <p>Latest shipments requiring delivery recovery</p>
                </div>

                <button
                  className="textbtn"
                  onClick={() => setTab('Shipments')}
                >
                  View all <ArrowUpRight size={15} />
                </button>
              </div>

              <ShipmentTable
                rows={filtered.slice(0, 6)}
                onOpen={openChat}
              />
            </section>
          </>
        )}

        {/* SHIPMENTS */}

        {tab === 'Shipments' && (
          <section className="panel">
            <div className="panelhead">
              <div>
                <h3>Shipment queue</h3>
                <p>Filter and open a customer recovery conversation</p>
              </div>

              <div className="search">
                <Search size={16} />

                <input
                  placeholder="Search AWB"
                  value={query}
                  onChange={e => setQuery(e.target.value)}
                />
              </div>
            </div>

            <ShipmentTable
              rows={filtered}
              onOpen={openChat}
            />
          </section>
        )}

        {/* CONVERSATIONS */}

        {tab === 'Conversations' && (
          <div className="conversationlayout">
            <section className="panel">
              <div className="panelhead">
                <div>
                  <h3>Customer conversations</h3>
                  <p>All available shipments</p>
                </div>

                <button
                  className="secondary"
                  onClick={loadDemo}
                  disabled={busy}
                >
                  <Package size={15} />
                  Load Demo Data
                </button>
              </div>

              {rows.length === 0 ? (
                <div className="empty">
                  <AlertTriangle />
                  <p>No shipments found.</p>

                  <button
                    className="secondary"
                    onClick={loadDemo}
                    disabled={busy}
                  >
                    Load Demo Data
                  </button>
                </div>
              ) : (
                rows.map(shipment => (
                  <button
                    className="conversationitem"
                    key={shipment.awb}
                    onClick={() => openChat(shipment)}
                  >
                    <span className="avatar">
                      {shipment.customer?.[0] || 'C'}
                    </span>

                    <span>
                      <b>{shipment.customer}</b>
                      <small>
                        {shipment.awb} · {shipment.language}
                      </small>
                    </span>

                    <ArrowUpRight size={15} />
                  </button>
                ))
              )}
            </section>

            <section className="panel chatpanel">
              <div className="panelhead">
                <div>
                  <h3>
                    {selected
                      ? selected.customer
                      : 'Select a conversation'}
                  </h3>

                  <p>
                    {selected
                      ? selected.awb + ' · ' + selected.reason
                      : 'Choose a shipment from the list'}
                  </p>
                </div>

                {selected && (
                  <button
                    className="secondary"
                    onClick={takeover}
                    disabled={busy}
                  >
                    <UserRound size={15} />
                    Human takeover
                  </button>
                )}
              </div>

              <div className="chatbody">
                {busy && !convId && (
                  <div className="empty">
                    Loading conversation...
                  </div>
                )}

                {!msgs.length && !busy && (
                  <div className="empty">
                    <MessageSquare />
                    <p>Open a shipment to start chatting.</p>
                  </div>
                )}

                {msgs.map((message, index) => (
                  <div
                    className={'bubble ' + message.sender}
                    key={index}
                  >
                    <small>
                      {message.sender === 'agent'
                        ? 'Dellivery Assistant'
                        : 'Customer'}
                    </small>

                    {message.text}
                  </div>
                ))}
              </div>

              <div className="composer">
                <input
                  value={draft}
                  onChange={e => setDraft(e.target.value)}
                  placeholder="Type a customer reply to test the agent..."
                  disabled={!convId || busy}
                  onKeyDown={e => {
                    if (e.key === 'Enter') send();
                  }}
                />

                <button
                  onClick={send}
                  disabled={!convId || busy || !draft.trim()}
                >
                  <Send size={17} />
                </button>
              </div>
            </section>
          </div>
        )}

        {/* ACTIVITY */}

        {tab === 'Activity' && (
          <section className="panel">
            <h3>Shipment activity</h3>
            <p>Latest recovery events</p>

            {rows.map(shipment => (
              <div className="activityrow" key={shipment.awb}>
                <Clock3 size={17} />

                <span>
                  <b>{shipment.awb}</b>
                  <small>
                    {shipment.outcome?.replace(/_/g, ' ')}
                    {' · '}
                    {shipment.reason}
                  </small>
                </span>

                <span className="pill">
                  {shipment.status}
                </span>
              </div>
            ))}
          </section>
        )}

        {/* SAFETY */}

        {tab === 'Safety' && (
          <section className="panel safety">
            <ShieldCheck size={35} />

            <h3>Customer safety controls</h3>

            <div className="safetygrid">
              <div>
                <b>PII masking</b>
                <p>
                  Phone numbers and email addresses are masked
                  before prompt/log boundaries.
                </p>
              </div>

              <div>
                <b>STOP opt-out</b>
                <p>
                  STOP closes the recovery flow and suppresses
                  further reminders.
                </p>
              </div>

              <div>
                <b>No false promises</b>
                <p>
                  The agent never promises refunds, discounts
                  or guaranteed delivery.
                </p>
              </div>

              <div>
                <b>Human takeover</b>
                <p>
                  Operations can take over a shipment
                  conversation at any time.
                </p>
              </div>
            </div>
          </section>
        )}

        <footer>
          DELLIVERY NDR RESCUE
          <span> · </span>
          Forward Deployed Engineer Pilot
          <span> · </span>
          API-backed workspace
        </footer>
      </main>
    </div>
  );
}

function ShipmentTable({
  rows,
  onOpen
}: {
  rows: Shipment[];
  onOpen: (s: Shipment) => void;
}) {
  return (
    <div className="tablewrap">
      <table>
        <thead>
          <tr>
            <th>SHIPMENT</th>
            <th>FAILURE REASON</th>
            <th>LANGUAGE</th>
            <th>STATUS</th>
            <th>OUTCOME</th>
            <th></th>
          </tr>
        </thead>

        <tbody>
          {rows.map(shipment => (
            <tr key={shipment.awb}>
              <td>
                <b>{shipment.awb}</b>
                <small>
                  {shipment.customer} · {shipment.city}
                </small>
              </td>

              <td>
                {shipment.reason?.replace(/_/g, ' ')}
              </td>

              <td>{shipment.language}</td>

              <td>
                <span className="pill">
                  {shipment.status}
                </span>
              </td>

              <td>
                {shipment.rescued ? (
                  <span className="good">Rescued</span>
                ) : (
                  shipment.outcome?.replace(/_/g, ' ')
                )}
              </td>

              <td>
                <button
                  className="openbtn"
                  onClick={() => onOpen(shipment)}
                >
                  Open chat <ArrowUpRight size={14} />
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      {!rows.length && (
        <div className="empty">
          <AlertTriangle />
          No shipments yet. Load demo data or synchronize TMS.
        </div>
      )}
    </div>
  );
}
