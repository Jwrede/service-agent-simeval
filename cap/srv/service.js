// State rules of the ERP. They hold for every caller of the OData API.
const cds = require('@sap/cds')

module.exports = class CustomerService extends cds.ApplicationService {
  init() {
    const db = cds.entities('svc')

    const openOrder = async (req, id) => {
      const o = await SELECT.one.from(db.SalesOrders).where({ ID: id })
      if (!o) return req.reject(404, `order ${id} not found`)
      if (o.status !== 'open') return req.reject(409, `order ${id} is ${o.status}; only open orders can be changed`)
      return o
    }
    const nextId = async entity => ((await SELECT.one`max(ID) as m`.from(entity))?.m || 0) + 1

    this.on('cancelOrder', async req => {
      const { order, reason } = req.data
      if (!(await openOrder(req, order))) return
      await UPDATE(db.SalesOrders).set({ status: 'cancelled', cancelReason: reason || '' }).where({ ID: order })
      return SELECT.one.from(db.SalesOrders).where({ ID: order })
    })

    this.on('changeAddress', async req => {
      const { order, street, zip, city } = req.data
      if (!street || !zip || !city) return req.reject(400, 'street, zip and city are required')
      if (!(await openOrder(req, order))) return
      await UPDATE(db.SalesOrders).set({ shipStreet: street, shipZip: zip, shipCity: city }).where({ ID: order })
      return SELECT.one.from(db.SalesOrders).where({ ID: order })
    })

    this.on('createReturn', async req => {
      const { order, itemNo, quantity, reason } = req.data
      const o = await SELECT.one.from(db.SalesOrders).where({ ID: order })
      if (!o) return req.reject(404, `order ${order} not found`)
      if (o.status !== 'delivered') return req.reject(409, `order ${order} is ${o.status}; only delivered orders can be returned`)
      const it = await SELECT.one.from(db.SalesOrderItems).where({ order_ID: order, itemNo })
      if (!it) return req.reject(404, `order ${order} has no item ${itemNo}`)
      const left = it.quantity - (it.returnedQty || 0)
      if (!Number.isInteger(quantity) || quantity < 1 || quantity > left)
        return req.reject(409, `item ${itemNo} of order ${order}: ${left} piece(s) can still be returned, requested ${quantity}`)
      const ID = await nextId(db.Returns)
      const refund = Math.round(quantity * Number(it.unitPrice) * 100) / 100
      await INSERT.into(db.Returns).entries({ ID, order_ID: order, itemNo, quantity, reason: reason || '', refund, refundTo: o.payment })
      await UPDATE(db.SalesOrderItems).set({ returnedQty: (it.returnedQty || 0) + quantity }).where({ order_ID: order, itemNo })
      return SELECT.one.from(db.Returns).where({ ID })
    })

    this.on('escalate', async req => {
      const { customer, order, summary } = req.data
      if (!summary) return req.reject(400, 'summary is required')
      const ID = await nextId(db.Escalations)
      await INSERT.into(db.Escalations).entries({ ID, customer_ID: customer || null, order_ID: order || null, summary })
      return SELECT.one.from(db.Escalations).where({ ID })
    })

    return super.init()
  }
}
