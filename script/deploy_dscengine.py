from src import dsc_engine
from moccasin.boa_tools import VyperContract
from moccasin.config import get_active_network

def deploy_dscengine(dsc: VyperContract) -> VyperContract:
    active_network = get_active_network()

    eth_usd = active_network.manifest_named("eth_usd_price_feed")
    btc_usd = active_network.manifest_named("btc_usd_price_feed")
    weth = active_network.manifest_named("weth")
    wbtc = active_network.manifest_named("wbtc")

    contract = dsc_engine.deploy(
        [weth.address, wbtc.address], [eth_usd.address, btc_usd.address], dsc
    )

    dsc.set_minter(contract.address, True)
    dsc.transfer_ownership(contract.address)
    return contract

def moccasin_main() -> VyperContract:
    active_network = get_active_network()
    dsc = active_network.manifest_named("decentralized_stable_coin")
    return deploy_dscengine(dsc)