import test from "node:test";
import assert from "node:assert/strict";
import {notificationScope,readUnreadCount,readInbox} from "../src/notificationApi.js";

const row={id:1,application:2,kind:"status_changed",placement_title:"Практика",message:"Заявка изменена.",
  reason:"",created_at:"2026-12-25T01:00:00Z",read_at:null,is_read:false};

test("уведомления только для роли и конкретной учётной записи",()=>{
  assert.equal(notificationScope(null),null);
  assert.equal(notificationScope({authenticated:false,user:{username:"x",role:"student"}}),null);
  assert.equal(notificationScope({authenticated:true,user:{username:"x",role:"staff"}}),null);
  const first=notificationScope({authenticated:true,user:{username:"x",role:"student"}});
  assert.ok(first);
  assert.notEqual(first, notificationScope({authenticated:true,user:{username:"y",role:"student"}}));
  assert.notEqual(first, notificationScope({authenticated:true,user:{username:"x",role:"curator"}}));
});

test("счётчик и список не подменяют отсутствующие или противоречивые данные нулями",()=>{
  assert.equal(readUnreadCount({unread_count:0}),0);
  for(const payload of [{},{unread_count:-1},{unread_count:"3"},null]) assert.throws(()=>readUnreadCount(payload));
  assert.deepEqual(readInbox({count:1,unread_count:1,results:[row]}),{count:1,unread_count:1,results:[row]});
  assert.throws(()=>readInbox({count:1,unread_count:1,results:[{...row,is_read:true}]}));
  assert.throws(()=>readInbox({count:1,unread_count:1,results:[{...row,created_at:"not a date"}]}));
  assert.throws(()=>readInbox({count:1,unread_count:1,results:[{...row,kind:"forged"}]}));
});
