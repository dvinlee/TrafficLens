// Dijalankan Vercel sebelum setiap berkas dikirim. Aturannya ada di api/_inti.js.
// Tanpa nilai kembali, permintaannya diteruskan ke berkas yang diminta.
import { jaga } from "./api/_inti.js";

export const config = { runtime: "nodejs" };

export default function middleware(request) {
  return jaga(request, process.env);
}
