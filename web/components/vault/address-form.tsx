"use client";

import { useId, useState } from "react";
import { Loader2, Lock } from "lucide-react";
import { api, errorMessage } from "@/lib/api";
import type { AddressInput, MaskedAddress } from "@/lib/contracts";

const UFS = "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split(" ");

const EMPTY: AddressInput = { label: "Home", recipient: "", postal_code: "", street: "", number: "", complement: "", district: "", city: "", state: "SP", cpf: "" };

const maskCpf = (v: string) => {
  const d = v.replace(/\D/g, "").slice(0, 11);
  return d.replace(/^(\d{3})(\d)/, "$1.$2").replace(/^(\d{3})\.(\d{3})(\d)/, "$1.$2.$3").replace(/\.(\d{3})(\d{1,2})$/, ".$1-$2");
};

const maskCep = (v: string) => {
  const d = v.replace(/\D/g, "").slice(0, 8);
  return d.length > 5 ? `${d.slice(0, 5)}-${d.slice(5)}` : d;
};

/**
 * Address form. The data goes straight to POST /vault/addresses (encrypted in the vault) and the
 * form is cleared right after: once sent, only the mask and the `vault://addr/…` ref are shown.
 */
export function AddressForm({ onSaved, compact = false }: { onSaved: (a: MaskedAddress) => void; compact?: boolean }) {
  const id = useId();
  const [v, setV] = useState<AddressInput>(EMPTY);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const set = (k: keyof AddressInput) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setV((s) => ({ ...s, [k]: k === "postal_code" ? maskCep(e.target.value) : k === "cpf" ? maskCpf(e.target.value) : e.target.value }));

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!/^\d{5}-\d{3}$/.test(v.postal_code)) return setError("Invalid CEP (format 00000-000).");
    const missing = (["label", "recipient", "street", "number", "city"] as const).filter((k) => !v[k].trim());
    if (v.cpf && !/^\d{3}\.\d{3}\.\d{3}-\d{2}$/.test(v.cpf)) return setError("Incomplete CPF (format 000.000.000-00).");
    if (missing.length) return setError("Fill in all required fields.");
    setBusy(true);
    try {
      const saved = await api.addAddress({
        ...v,
        complement: v.complement?.trim() || undefined,
        district: v.district?.trim() || undefined,
        cpf: v.cpf || undefined,
      });
      setV(EMPTY); // nunca reexibir o que foi digitado
      onSaved(saved);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const field = (k: keyof AddressInput, label: string, props: React.InputHTMLAttributes<HTMLInputElement> = {}, span = "sm:col-span-6") => (
    <div className={span}>
      <label htmlFor={`${id}-${k}`} className="label">
        {label}
        {props.required === false ? <span className="text-slate"> · optional</span> : null}
      </label>
      <input id={`${id}-${k}`} className="field" value={v[k] ?? ""} onChange={set(k)} required {...props} />
    </div>
  );

  return (
    <form onSubmit={submit} noValidate className="grid gap-5 sm:grid-cols-12" aria-describedby={error ? `${id}-err` : undefined}>
      {field("label", "Nickname", { maxLength: 40, autoComplete: "off", placeholder: "Home, Work…" }, "sm:col-span-4")}
      {field("recipient", "Recipient", { maxLength: 80, autoComplete: "shipping name" }, "sm:col-span-8")}
      {field("postal_code", "Postal code (CEP)", { inputMode: "numeric", autoComplete: "shipping postal-code", placeholder: "00000-000", maxLength: 9 }, "sm:col-span-4")}
      {field("street", "Street", { maxLength: 120, autoComplete: "shipping address-line1" }, "sm:col-span-8")}
      {field("number", "Number", { maxLength: 10, autoComplete: "off" }, "sm:col-span-3")}
      {field("complement", "Apt, suite", { maxLength: 60, autoComplete: "shipping address-line2", required: false }, "sm:col-span-4")}
      {field("district", "Neighborhood", { maxLength: 60, autoComplete: "shipping address-level3", required: false }, "sm:col-span-5")}
      {field("city", "City", { maxLength: 60, autoComplete: "shipping address-level2" }, compact ? "sm:col-span-8" : "sm:col-span-9")}
      <div className={compact ? "sm:col-span-4" : "sm:col-span-3"}>
        <label htmlFor={`${id}-state`} className="label">
          State
        </label>
        <select id={`${id}-state`} className="field" value={v.state} onChange={set("state")} autoComplete="shipping address-level1">
          {UFS.map((u) => (
            <option key={u} value={u}>
              {u}
            </option>
          ))}
        </select>
      </div>

      {field(
        "cpf",
        "Recipient CPF",
        { inputMode: "numeric", autoComplete: "off", placeholder: "000.000.000-00", maxLength: 14, required: false },
        "sm:col-span-6",
      )}
      <p className="self-end text-[13px] text-slate sm:col-span-6">Some Brazilian stores need a CPF for the invoice. It is encrypted and never reaches the agent.</p>

      <div className="flex flex-col gap-4 sm:col-span-12 sm:flex-row sm:items-center">
        <button type="submit" className="btn btn-lg btn-frost" disabled={busy}>
          {busy ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Lock className="size-4" aria-hidden />}
          {busy ? "Encrypting in the vault…" : "Save to vault"}
        </button>
        <p className="text-[13px] text-smoke">Encrypted with AES-256-GCM. The agent only sees a vault://addr/… reference.</p>
      </div>
      <div aria-live="assertive" className="sm:col-span-12">
        {error && (
          <p id={`${id}-err`} role="alert" className="border-l-2 border-danger pl-3 text-[14px] text-danger">
            {error}
          </p>
        )}
      </div>
    </form>
  );
}

export function MaskedAddressCard({ a }: { a: MaskedAddress }) {
  return (
    <div className="panel-flat p-4">
      <div className="flex items-center justify-between gap-3">
        <span className="text-[15px] text-frost">{a.label}</span>
      </div>
      <p className="mt-2 font-mono text-[12px] text-ash">{a.masked}</p>
      <p className="mt-1 break-all font-mono text-[11px] text-slate">{a.ref}</p>
    </div>
  );
}
