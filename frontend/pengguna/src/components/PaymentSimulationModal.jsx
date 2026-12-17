import { useState } from 'react';
import {
  Banknote,
  CheckCircle2,
  Clock,
  CreditCard,
  QrCode,
  Receipt,
  Store,
  X,
  XCircle,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { voucherService } from '../services/api';
import { formatRupiah } from '../utils/format';

const PAYMENT_METHODS = [
  { value: 'online', label: 'Online', icon: CreditCard },
  { value: 'qris', label: 'QRIS', icon: QrCode },
  { value: 'cash', label: 'Tunai', icon: Banknote },
];

function PaymentSimulationModalContent({ order, onClose, onSettled }) {
  const { showToast } = useAuth();
  const initialMethod = PAYMENT_METHODS.some((m) => m.value === order.payment_method)
    ? order.payment_method
    : 'online';

  const [paymentMethod, setPaymentMethod] = useState(initialMethod);
  const [payingOutcome, setPayingOutcome] = useState(null);

  const isPaying = payingOutcome !== null;

  const handleClose = () => {
    if (isPaying) return;
    onClose();
  };

  const handleSimulate = async (outcome) => {
    if (isPaying) return;
    setPayingOutcome(outcome);
    try {
      const res = await voucherService.payTransaction(
        order.transaction_id,
        outcome,
        paymentMethod
      );

      if (res.payment_status === 'paid' && res.voucher) {
        showToast(
          `Pembayaran berhasil! Kode voucher ${res.voucher.voucher_code} sudah tersedia di halaman Voucher.`,
          'success'
        );
      } else {
        showToast(
          'Pembayaran gagal. Stok tidak dipotong dan voucher belum diterbitkan. Silakan klik Klaim lagi untuk mencoba ulang.',
          'error'
        );
      }

      onClose();
      await onSettled?.(res);
    } catch (err) {
      const statusCode = err.response?.status;
      const detail =
        err.response?.data?.detail ||
        'Gagal memproses simulasi pembayaran. Pastikan koneksi ke server tersedia.';
      showToast(detail, 'error');

      if (statusCode === 404 || statusCode === 409) {
        onClose();
        await onSettled?.(null);
      }
    } finally {
      setPayingOutcome(null);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/55 backdrop-blur-xs p-4 overflow-y-auto"
      onClick={handleClose}
    >
      <div
        className="bg-white rounded-3xl max-w-md w-full overflow-hidden shadow-2xl border border-[#E4F0CC] my-auto"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="bg-gradient-to-r from-[#3E8E22] to-[#236D1B] px-6 py-4 flex items-center justify-between text-white">
          <div className="flex items-center gap-2.5">
            <Receipt className="w-5 h-5 text-[#D4F07D]" />
            <h2 className="text-lg font-bold">Simulasi Pembayaran</h2>
          </div>
          <button
            type="button"
            disabled={isPaying}
            onClick={handleClose}
            className="p-1.5 rounded-full hover:bg-white/15 transition cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed"
            aria-label="Tutup"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-6 space-y-5">
          {/* Status badge */}
          <div className="flex items-center justify-between gap-2 bg-amber-50 border border-amber-200 px-3.5 py-2.5 rounded-2xl">
            <span className="inline-flex items-center gap-1.5 text-xs font-bold text-amber-900">
              <Clock className="w-4 h-4 text-amber-700" />
              Status Pembayaran
            </span>
            <span className="px-2.5 py-0.5 rounded-full text-xs font-bold bg-amber-100 text-amber-900 border border-amber-300">
              Menunggu Pembayaran
            </span>
          </div>

          {/* Order Summary */}
          <div className="rounded-2xl bg-[#F6FBE9] border border-[#E3F0CA] p-4 space-y-3">
            <div>
              {order.tenant_name && (
                <p className="text-xs font-semibold text-[#3E8E22] inline-flex items-center gap-1.5">
                  <Store className="w-3.5 h-3.5" />
                  <span>{order.tenant_name}</span>
                </p>
              )}
              <h3 className="text-lg font-extrabold text-[#1D2B1A] mt-0.5">
                {order.product_name}
              </h3>
            </div>

            <div className="border-t border-[#DCEBBF] pt-3 space-y-2 text-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[#5A6B55]">Kode Transaksi</span>
                <span className="font-mono font-bold text-[#1A5314]">
                  {order.transaction_code}
                </span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-[#5A6B55]">Total Pembayaran</span>
                <span className="text-lg font-extrabold text-[#DC2626]">
                  {formatRupiah(order.total_amount)}
                </span>
              </div>
            </div>
          </div>

          {/* Payment Method Selector */}
          <div>
            <p className="text-xs font-bold uppercase tracking-wider text-[#5A6B55] mb-2.5">
              Pilih Metode Pembayaran
            </p>
            <div className="grid grid-cols-3 gap-2.5">
              {PAYMENT_METHODS.map((method) => {
                const Icon = method.icon;
                const selected = paymentMethod === method.value;
                return (
                  <button
                    key={method.value}
                    type="button"
                    disabled={isPaying}
                    onClick={() => setPaymentMethod(method.value)}
                    className={`flex flex-col items-center justify-center gap-1.5 py-2.5 px-3 rounded-xl border text-xs font-bold transition cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed ${
                      selected
                        ? 'bg-[#D4F07D] text-[#1A5314] border-[#8CC63F] shadow-xs'
                        : 'bg-white text-[#3F5338] border-[#DCEBBF] hover:bg-[#F2FAE0]'
                    }`}
                  >
                    <Icon className="w-4 h-4" />
                    <span>{method.label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <p className="text-xs text-[#5A6B55] leading-relaxed">
            Ini adalah simulasi pembayaran untuk demonstrasi proyek. Stok hanya dikurangi dan
            voucher diterbitkan setelah pembayaran berhasil.
          </p>

          {/* Simulation Actions */}
          <div className="space-y-2.5 pt-1">
            <button
              type="button"
              disabled={isPaying}
              onClick={() => handleSimulate('paid')}
              className="w-full inline-flex items-center justify-center gap-2 py-3 px-4 rounded-xl bg-[#236D1B] hover:bg-[#195413] text-white text-sm font-bold transition cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed"
            >
              <CheckCircle2 className="w-4 h-4" />
              <span>
                {payingOutcome === 'paid'
                  ? 'Memproses Pembayaran...'
                  : 'Simulasikan Pembayaran Berhasil'}
              </span>
            </button>

            <button
              type="button"
              disabled={isPaying}
              onClick={() => handleSimulate('failed')}
              className="w-full inline-flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl bg-red-50 hover:bg-red-100 text-red-700 border border-red-200 text-sm font-bold transition cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed"
            >
              <XCircle className="w-4 h-4" />
              <span>
                {payingOutcome === 'failed'
                  ? 'Membatalkan Pembayaran...'
                  : 'Simulasikan Pembayaran Gagal'}
              </span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function PaymentSimulationModal({ order, onClose, onSettled }) {
  if (!order) return null;
  return (
    <PaymentSimulationModalContent
      key={order.transaction_id}
      order={order}
      onClose={onClose}
      onSettled={onSettled}
    />
  );
}
