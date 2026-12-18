import { login, Pembatas } from "./_inti.js";

const pembatas = new Pembatas();
export const POST = request => login(request, process.env, pembatas);
