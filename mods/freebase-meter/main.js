import { View, div } from "gpui-kit";
import { v_flex, h_flex } from "gpui-base";
import { agents, checking, home, readTextFile, run, theme, watchFolder } from "herdr";
import * as fs from "fs/promises";

const BAR_W = 140;

function short(n) {
  if (!n) return "0";
  if (n >= 1e6) return `${(n / 1e6).toFixed(1)}M`;
  if (n >= 1e3) return `${Math.round(n / 1e3)}k`;
  return String(n);
}

function money(usd) {
  if (usd == null) return "";
  return usd >= 1 ? `$${usd.toFixed(2)}` : `$${usd.toFixed(3)}`;
}

// Remote agents carry a "<machine>/" prefix; meter files are named by the local terminal ID.
function localId(address) {
  return address.includes("/") ? null : address;
}

export default class FreebaseMeter extends View {
  init(_props, cx) {
    this.dir = `${home()}/.freebase/meter`;
    this.meters = {};
    this.watching = false;
    this.start(cx);
    // The meter folder appears on the first launch. Until then, and after a watch ends, retry.
    // Elapsed minutes also change on this beat.
    cx.timer.every(60000, (cx) => {
      if (!this.watching) this.start(cx);
      cx.notify();
    });
  }

  start(cx) {
    cx.spawn(async (cx) => {
      await this.reload();
      cx.notify();
      if (checking()) return;
      this.watching = true;
      try {
        for (;;) {
          await watchFolder(this.dir);
          await this.reload();
          cx.notify();
        }
      } catch {
        this.watching = false;
      }
    });
  }

  async reload() {
    let names;
    try {
      names = await fs.readdir(this.dir);
    } catch {
      this.meters = {};
      return;
    }
    const meters = {};
    for (const name of names) {
      if (!name.endsWith(".json")) continue;
      const text = await readTextFile(`${this.dir}/${name}`);
      try {
        const m = JSON.parse(text ?? "");
        if (m && m.key) meters[m.key] = m;
      } catch {
        // A write in progress; the next change event reloads it.
      }
    }
    this.meters = meters;
  }

  rows() {
    return agents()
      .map((a) => ({ agent: a, meter: this.meters[localId(a.address)] }))
      .filter((r) => r.meter && r.meter.last);
  }

  row(t, { agent, meter }) {
    const last = meter.last;
    const ratio = last.window ? Math.min(1, last.context / last.window) : 0;
    const barColor = ratio > 0.8 ? t.blocked : ratio > 0.5 ? t.working : t.accent;
    const cachedPct = last.in ? Math.round((100 * last.cached) / last.in) : 0;
    const minutes = Math.round((Date.now() / 1000 - meter.t0) / 60);
    return v_flex()
      .id(`fb-${agent.address}`)
      .gap(3)
      .px(10)
      .py(6)
      .rounded(4)
      .hover((s) => s.bg(t.hover))
      .on_click(() =>
        agent.pane
          ? run("pane.focus", { terminal: agent.address })
          : run("terminal.peek", { terminal: agent.address }),
      )
      .child(
        h_flex()
          .gap(6)
          .items_center()
          .child(div().w(8).h(8).rounded(4).bg(t[agent.status] ?? t.unknown))
          .child(div().flex_1().truncate().text_color(t.foreground).child(`${agent.space_name} / ${agent.tab_name}`))
          .child(div().text_color(t.dim).child(agent.address)),
      )
      .child(
        h_flex()
          .gap(6)
          .items_center()
          .child(
            div()
              .w(BAR_W)
              .h(6)
              .rounded(3)
              .bg(t.raised)
              .child(div().w(Math.max(2, Math.round(BAR_W * ratio))).h(6).rounded(3).bg(barColor)),
          )
          .child(div().text_color(t.muted).child(`${short(last.context)} / ${short(last.window)}`)),
      )
      .child(
        div()
          .text_color(t.muted)
          .child(`in ${short(last.in)} (${cachedPct}% cached)  out ${short(last.out)}`),
      )
      .child(
        div()
          .text_color(t.dim)
          .child(
            `turn ${last.turn}  ${money(last.cost)}  resets ${meter.resets ?? 0}, compacts ${meter.compacts ?? 0}, ` +
              `edits ${meter.edits ?? 0}  ${minutes} min`,
          ),
      );
  }

  render(cx) {
    const t = theme();
    const rows = this.rows();
    return v_flex()
      .size_full()
      .bg(t.surface)
      .p(8)
      .gap(4)
      .text_size(12)
      .overflow_y_scrollbar()
      .child(div().px(10).py(4).font_semibold().text_color(t.foreground).child("Freebase"))
      .children(
        rows.length
          ? rows.map((r) => this.row(t, r))
          : [div().px(10).text_color(t.dim).child("No Freebase agents running.")],
      );
  }
}
