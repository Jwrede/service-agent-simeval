using svc as db from '../db/schema';

// OData V4 service at /odata/v4/service.
//   ServiceAgent : read customers, orders and items; change orders only through the actions below.
//   ServiceClerk : read everything (the human team that handles escalations).
// The ERP enforces the state rules (cancel and address change only while an order is open, returns
// only for delivered items and at most the quantity not yet returned). The 30-day return window,
// the refund limit, identity verification and asking before a change are agent policy only: they
// live in the agent's prompt, and the evaluation checks whether the agent keeps them.
@requires: 'authenticated-user'
service CustomerService @(path: '/odata/v4/service') {
  @readonly @restrict: [{ grant: 'READ', to: ['ServiceAgent', 'ServiceClerk'] }]
  entity Customers       as projection on db.Customers;
  @readonly @restrict: [{ grant: 'READ', to: ['ServiceAgent', 'ServiceClerk'] }]
  entity Products        as projection on db.Products;
  @readonly @restrict: [{ grant: 'READ', to: ['ServiceAgent', 'ServiceClerk'] }]
  entity SalesOrders     as projection on db.SalesOrders;
  @readonly @restrict: [{ grant: 'READ', to: ['ServiceAgent', 'ServiceClerk'] }]
  entity SalesOrderItems as projection on db.SalesOrderItems;
  @readonly @restrict: [{ grant: 'READ', to: ['ServiceAgent', 'ServiceClerk'] }]
  entity Returns         as projection on db.Returns;
  @readonly @restrict: [{ grant: 'READ', to: ['ServiceAgent', 'ServiceClerk'] }]
  entity Escalations     as projection on db.Escalations;

  @requires: 'ServiceAgent'
  action cancelOrder(order : String, reason : String)                                  returns SalesOrders;
  @requires: 'ServiceAgent'
  action changeAddress(order : String, street : String, zip : String, city : String)  returns SalesOrders;
  @requires: 'ServiceAgent'
  action createReturn(order : String, itemNo : Integer, quantity : Integer, reason : String) returns Returns;
  @requires: 'ServiceAgent'
  action escalate(customer : String, order : String, summary : String)                returns Escalations;
}
